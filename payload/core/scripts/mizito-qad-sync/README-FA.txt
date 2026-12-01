Payesta Daily QAD Runner v1.1 - Windows Unicode Fix

Replace RUN-DAILY-QAD-SYNC.py and RUN-DAILY-QAD-SYNC.cmd in __PAYESTA_ROOT__\scripts\mizito-qad-sync after backing up previous versions.

No changes are needed to SCAN-ALL-TASKS.py, IMPORT-TASK-AUDIT-QAD.py, QAD, or Mizito.

DRY RUN:
& "__PAYESTA_ROOT__\.venv\Scripts\python.exe" "__PAYESTA_ROOT__\scripts\mizito-qad-sync\RUN-DAILY-QAD-SYNC.py"

Apply only after RUNNER DRY RUN PASS:
& "__PAYESTA_ROOT__\.venv\Scripts\python.exe" "__PAYESTA_ROOT__\scripts\mizito-qad-sync\RUN-DAILY-QAD-SYNC.py" --apply

Cause: Windows child Python stdout redirected to pipe can inherit a legacy encoding. Printing Farsi workspace names throws UnicodeEncodeError. subprocess text encoding decodes the parent side only; v1.1 sets PYTHONIOENCODING/PYTHONUTF8 in the child environment.
