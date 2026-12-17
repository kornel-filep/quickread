# Keep account management separate from private reading data

Use Amazon Cognito for passwords, recovery and multi-factor authentication so QuickRead does not have to store a password for each reader.
QuickRead controls admission through invite codes and requires a second factor for the sole administrator.
The administrator can manage accounts, but the app gives the administrator access only to their own reading data.
