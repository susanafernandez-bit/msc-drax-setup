# Admin Centre deep links into a customer instance

Verified on `tngdigitalhelp` by Lexie in the live instance, 12 October 2026, while linking named objects in a client-facing recommendation doc, and the fuller set verified on `amaysimaustralia` on 13 October 2026 while linking a review workbook. The full set (trigger, automation, SLA policy, macro, view, webhook, ticket form) then verified on `tangoenergycs` on 22 October 2026 by Lexie's sample clicks in the PBE review workbook's link pass, and the ticket field shape the same day from her clicked URLs (form, field, macro and view). Zendesk does not document these URL shapes, and they are not guaranteed identical across instances, so verify on the account before shipping a link in anything customer-facing.

| Object | URL shape | Notes |
|---|---|---|
| Single trigger | `https://{subdomain}.zendesk.com/admin/objects-rules/rules/triggers/{trigger_id}` | Verified on both tngdigitalhelp (12 Oct 2026) and amaysimaustralia (13 Oct 2026). Works with the trigger ID from the API pull. On tngdigitalhelp the shape was `/admin/objects-rules/rules/triggers/{id}`, not the `/admin/workspaces/triggers/triggers/{id}` shape other Zendesk surfaces use |
| Automation | `https://{subdomain}.zendesk.com/admin/objects-rules/rules/automations/{automation_id}` | Verified on amaysimaustralia, 13 Oct 2026. Numeric ID from the API pull |
| Group | `https://{subdomain}.zendesk.com/admin/people/team/groups/{group_id}` | Verified on amaysimaustralia, 13 Oct 2026 (previously unverified), and on tangoenergycs, 16 Oct 2026 (Lexie's click-check on the PBE dry-run draft) |
| SLA policy | `https://{subdomain}.zendesk.com/admin/objects-rules/rules/slas/edit-policy/sla/{sla_id}` | Verified on amaysimaustralia, 13 Oct 2026 |
| Group SLA policy | `https://{subdomain}.zendesk.com/admin/objects-rules/rules/slas/edit-policy/group-sla/{id}` | Verified on amaysimaustralia, 13 Oct 2026. The ID is the ULID-style string the API returns (e.g. `01KW8GB8FQASFCZJXSQCWHJ948`), not a number |
| Macro | `https://{subdomain}.zendesk.com/admin/workspaces/agent-workspace/macros/{macro_id}` | Verified on amaysimaustralia, 13 Oct 2026 |
| View | `https://{subdomain}.zendesk.com/admin/workspaces/agent-workspace/views/{view_id}` | Verified on amaysimaustralia, 13 Oct 2026 |
| Webhook | `https://{subdomain}.zendesk.com/admin/apps-integrations/webhooks/webhooks/{id}/details` | Verified on amaysimaustralia, 13 Oct 2026. The ID is the ULID-style string the API returns (e.g. `01KAWSZ9Y6XNG9RRXZ7DDQVYXT`) |
| Ticket form | `https://{subdomain}.zendesk.com/admin/objects-rules/tickets/ticket-forms/edit/{form_id}` | Verified on amaysimaustralia, 13 Oct 2026 (sample ids 2750, 360004732934, 1500002818181, 360001912113, all from the API pull) |
| Agent-facing ticket | `https://{subdomain}.zendesk.com/agent/tickets/{ticket_id}` | Verified on amaysimaustralia (used for the review's sample tickets and the reports workbook's ticket tabs, 13 Oct 2026) |
| Business hours schedules | `https://{subdomain}.zendesk.com/admin/objects-rules/rules/schedules` | List page only. Selecting a schedule in Admin Centre does not change the URL, so there is no deep link to a single schedule. Link the list and name the schedule in the text |
| Apps | `https://{subdomain}.zendesk.com/admin/apps-integrations/apps/support-apps` | List page only, verified on amaysimaustralia, 13 Oct 2026. No per-app URL, so app names stay unlinked |
| Ticket field | `https://{subdomain}.zendesk.com/admin/objects-rules/tickets/ticket-fields/{field_id}` | Verified on `tangoenergycs`, 22 October 2026 (Lexie's click on field 360012141676, in the PBE review's link pass) |
| Targets (legacy notification targets) | No verified shape | Name only until someone verifies a shape on the account |

Rules for using them:

- The reader needs an admin login on that instance, so these links belong in customer-facing docs to admins, not to end users
- Link the object by name, with the URL on the name. Do not paste raw URLs into the text (in a workbook, hyperlink the name cell with the name as the display text, never a raw-URL column)
- Where no object URL exists (schedules, apps), link the list page with wording that says so, never a link that looks like it points at the one object
- Verify the shape on the account's instance before shipping: the 404 risk is on the URL pattern, not the object, which comes verified from the config pull
- Nothing authored (a tool name, an assistant name) may ride along inside the artefact's metadata: cell comments carry an author field that the customer can see, so derivation notes go in visible cells, not comments (set 13 Oct 2026, from the AMY reports workbook)
