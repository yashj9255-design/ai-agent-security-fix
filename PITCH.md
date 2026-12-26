# AI Risk & Compliance Dashboard

## The business problem
Companies are letting AI assistants talk to customers and take actions: give discounts, read account records, send email. Without control, one persuasive message can leak a customer's data or give away revenue. Risk and compliance teams need to know who approved what, and be able to prove it.

## The solution
A one-page dashboard on top of a real sales assistant that I secured first (nine automated tests cover its attack cases). Every sensitive AI action stops at a human approval step and is recorded.

- **Approval queue** with deal value, requested discount and potential revenue reduction.
- **Approval rules:** up to 10% is automatic and logged; above 10% needs a Sales Manager; above 20% or a high-risk email needs a Sales Manager and a Risk Officer, two different people (four-eyes principle). Nobody can decide their own request (segregation of duties).
- **Data-protection checks** on outgoing email: verified contact, same company, or outside recipient.
- **Decision history** with reviewer, time and what actually ran, plus **CSV export**.
- **Risks and controls table** linking each risk to its control and the test that covers it.

## Target users
Risk and compliance officers, sales managers, internal audit, and AI governance leads in banking, financial services and consulting.

## Business value
- Fewer unauthorised discounts: the euro effect is shown before anyone clicks.
- Fewer data leaks: outgoing email is reviewed first.
- An audit trail that can be handed to an auditor.
- Clear separation of who asks and who approves.

## Relevance to financial risk, compliance and AI governance
Human-in-the-loop approval, four-eyes principle, segregation of duties, approval thresholds and an exportable audit log are standard controls in regulated finance. This shows them applied to AI agents.

## Honest limits
All data is fictional and simulated. Sign-in is simulated, history is held in memory, and data-protection detection is basic, not full data-loss prevention. A real deployment needs real identity, durable storage and fuller detection.

## Next upgrade
A tamper-evident hash chain on the decision history, so an auditor can prove no record was changed.
