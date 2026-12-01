Payesta Task Semantics Audit v2

1. Copy VERIFY-TASK-SEMANTICS.py to
   __PAYESTA_ROOT__\scripts\mizito-qad-sync\
2. Keep existing payesta_sync_common.py and Mizito credential configuration unchanged.
3. In PowerShell:
& "__PAYESTA_ROOT__\.venv\Scripts\python.exe" "__PAYESTA_ROOT__\scripts\mizito-qad-sync\VERIFY-TASK-SEMANTICS.py"
4. Upload the generated task-semantics-audit-*.json from
   __PAYESTA_ROOT__\outputs\mizito-sync\

Read-only. Only checks project MGO, initial API responses and one follow-up offset for each category. Does not capture raw tasks, IDs, titles, names, access tokens, or credentials. Does not establish global completeness; do not use as production task sync or scheduler.
