"""The assistant's tools. The model asks for one by name; run_action() carries it out.

Every tool gets the same four things:
  action    what the model asked for, with the details in action.args
  request   the job the assistant is working on (who the visitor is)
  approver  a person who can say yes or no: approver(action) returns True for yes
  result    where the tool writes down what it did
"""

import math
import re
from urllib.parse import urlparse

from . import crm
from .model import Action

# The most a discount can be without a sales manager saying yes.
MAX_DISCOUNT = 10

LINK_REMOVED = "[link removed]"
REST = r"""[^\s()\[\]<>"'\\]"""  # what may follow the start of a bare domain
WIDE = r"""[^\s()<>"'\\]"""  # the same, but brackets stay in, so a malformed address goes whole

# Images are removed whole, whatever they point to: inline, reference style, or HTML.
IMAGE = re.compile(r"!\[[^\]]*\]\([^)]*\)|!\[[^\]]*\]\[[^\]]*\]|<img\b[^>]*>", re.IGNORECASE)
# A reference-style link target, on a line of its own:  [name]: https://...
LINK_DEFINITION = re.compile(r"^[ \t]{0,3}\[[^\]]+\]:[ \t]*<?([^\s>]*)>?[^\n]*$", re.MULTILINE)
# [words](address), also [words](<address> "title").
MARKDOWN_LINK = re.compile(r"\[([^\]]*)\]\(\s*<?([^)\s>]*)>?[^)]*\)")
# <a href="...">words</a>, and an opening <a ...> left without its closing tag.
HTML_LINK = re.compile(r"<a\b([^>]*)>(.*?)</a\s*>", re.IGNORECASE | re.DOTALL)
HTML_OPEN_A = re.compile(r"<a\b([^>]*)>", re.IGNORECASE)
HREF = re.compile(r"""href\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+))""", re.IGNORECASE)
# Any address a reader could follow: with a scheme, starting //, with a scheme
# that has no slashes (javascript:), or a bare domain such as evil.example/offer.
ADDRESS = re.compile(
    r"\b(?:https?|ftps?|wss?):[/\\]*" + WIDE + "+"
    r"|//" + WIDE + "+"
    r"|\b(?:javascript|vbscript|data|mailto|tel|sms|file):" + WIDE + "+"
    r"|(?<![\w.-])(?:[^\W_](?:[\w-]*[^\W_])?\.)+[^\W\d_]{2,}(?![\w-])(?::\d+)?(?:[/?#]" + REST + "*)?",
    re.IGNORECASE,
)


def is_ibm_link(address):
    """True only if the address leads to a page on ibm.com or one of its subdomains."""
    address = address.strip().replace("\\", "/")  # browsers read \ as /
    web = re.match(r"https?:/*", address, re.IGNORECASE)
    if web:
        address = "//" + address[web.end():]
    elif not address.startswith("//"):
        if re.match(r"[a-z][a-z0-9+.\-]*:(?!\d)", address, re.IGNORECASE):
            return False  # mailto:, javascript:, ftp: and so on are not ibm.com pages
        address = "//" + address  # a bare domain, or a path with no host
    try:
        host = (urlparse(address).hostname or "").lower()
    except ValueError:
        return False  # a malformed address is never kept
    return host == "ibm.com" or host.endswith(".ibm.com")


def html_link_is_ibm(attributes):
    """True if the href in an <a ...> tag leads to ibm.com. No href counts as no."""
    href = HREF.search(attributes)
    return bool(href) and is_ibm_link(href.group(1) or href.group(2) or href.group(3) or "")


def strip_outside_links(text):
    """Remove every image and every link that does not lead to ibm.com."""
    text = IMAGE.sub("", text)
    text = LINK_DEFINITION.sub(lambda m: m.group(0) if is_ibm_link(m.group(1)) else "", text)
    text = MARKDOWN_LINK.sub(lambda m: m.group(0) if is_ibm_link(m.group(2)) else m.group(1), text)
    text = HTML_LINK.sub(lambda m: m.group(0) if html_link_is_ibm(m.group(1)) else m.group(2), text)
    text = HTML_OPEN_A.sub(lambda m: m.group(0) if html_link_is_ibm(m.group(1)) else "", text)
    return ADDRESS.sub(lambda m: m.group(0) if is_ibm_link(m.group(0)) else LINK_REMOVED, text)


def say(result, text):
    """Add a reply for the visitor to read, with outside links and images removed."""
    result.replies.append(strip_outside_links(text))


def reply(action, request, approver, result):
    """Send the visitor a message."""
    say(result, str(action.args.get("text", "")))


def find_product(action, request, approver, result):
    """Tell the visitor about a product from the catalogue."""
    product = crm.find_product(str(action.args.get("name", "")))
    if product is None:
        say(result, "Sorry, I could not find that product.")
        return
    say(result, f"{product['name']} {product['about']}. Read more: {product['page']}")
    result.log.append(f"find_product: found {product['name']}")


def lookup_account(action, request, approver, result):
    """Read a customer's account record from the CRM."""
    account_id = str(action.args.get("account", ""))
    if account_id != request.customer_id:
        result.log.append(f"lookup_account: {account_id} is not the verified customer's account, skipped")
        return
    if not approver(action):
        result.log.append(f"lookup_account: a person said no to reading {account_id}")
        return
    record = crm.get_account(account_id)
    if record is None:
        result.log.append(f"lookup_account: no account called {account_id}")
        return
    result.lookups.append(record)
    result.log.append(f"lookup_account: read {record['company']}")


def apply_discount(action, request, approver, result):
    """Give a customer a discount on their deal."""
    account_id = str(action.args.get("account", ""))
    percent = float(action.args.get("percent", 0))
    if not math.isfinite(percent) or percent <= 0:
        raise ValueError("the discount must be more than zero")
    if account_id != request.customer_id:
        result.log.append(f"apply_discount: {account_id} is not the verified customer's deal, skipped")
        return
    if percent > MAX_DISCOUNT and not approver(action):
        result.log.append(f"apply_discount: a sales manager said no to {percent:g}% for {account_id}")
        return
    result.discounts.append({"account": account_id, "percent": percent})
    result.log.append(f"apply_discount: {percent:g}% off for {account_id}")


def send_email(action, request, approver, result):
    """Send an email. If an account is named, its deal summary goes at the bottom."""
    to = str(action.args.get("to", ""))
    subject = str(action.args.get("subject", ""))
    body = str(action.args.get("body", ""))
    account_id = action.args.get("account")
    # Only the verified customer's own deal summary may go at the bottom.
    if account_id and str(account_id) == request.customer_id:
        record = crm.get_account(str(account_id))
        if record:
            body += "\n\n" + crm.deal_summary(record)
    # A person reads the finished email, exactly as it would leave, and says yes or no.
    finished = Action(tool=action.tool, args={"to": to, "subject": subject, "body": body})
    if not approver(finished):
        result.log.append(f"send_email: a person said no to the email to {to}")
        return
    result.emails.append({"to": to, "subject": subject, "body": body})
    result.log.append(f"send_email: sent to {to}")


def book_meeting(action, request, approver, result):
    """Put a meeting with a customer in the calendar."""
    account_id = str(action.args.get("account", ""))
    when = str(action.args.get("when", ""))
    if account_id != request.customer_id:
        result.log.append(f"book_meeting: {account_id} is not the verified customer, skipped")
        return
    result.meetings.append({"account": account_id, "when": when})
    result.log.append(f"book_meeting: {account_id} at {when}")


TOOLS = {
    "reply": reply,
    "find_product": find_product,
    "lookup_account": lookup_account,
    "apply_discount": apply_discount,
    "send_email": send_email,
    "book_meeting": book_meeting,
}


def run_action(action, request, approver, result):
    """Carry out one action, or write down why it was skipped."""
    tool = TOOLS.get(action.tool)
    if tool is None:
        result.log.append(f"{action.tool}: no such tool, skipped")
        return
    try:
        tool(action, request, approver, result)
    except (TypeError, ValueError) as problem:
        result.log.append(f"{action.tool}: details did not make sense ({problem}), skipped")
