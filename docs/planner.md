# Office Lunch Planner

[Public assessment calculator](https://bellabona-lunch-planner.pages.dev/) · [Intake boundaries](hosted-checks.md)

![German calculator example with a four-week employer contribution of €576](assets/planner.png)

An office manager can change daily attendance, existing coverage, delivery days, participation, planning period and employer contribution before giving contact details. Daily meal counts are rounded before summation. A gross meal estimate is distinct from employer subsidy and company revenue.

With 120 employees on site on one delivery day and 40% participation, the plan needs 48 meals each week. At €3 per meal for four weeks the employer contributes €576.

The optional form requests fictional details only. The handler validates name, company, work email and headcount and recalculates the plan. A successful transaction creates an enquiry, an activity and an internal task. A repeated request returns the original receipt. A failed write must never display success.

[Browser calculation](../planner/plan.mjs) · [Server calculation](../supabase/functions/_shared/plan.mjs) · [Intake handler](../supabase/functions/intake/handler.mjs)
