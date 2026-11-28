# SpendWise Serverless on AWS

A personal expense tracker rebuilt from a Flask + PostgreSQL app into a fully serverless application on AWS. Users sign up, log in, record expenses, attach receipts, search and filter, and view spending charts. Every user only sees their own data.

This is **Project 2** of my cloud portfolio. Project 1 (Flask + PostgreSQL on a server) lives at [Amrit-3/spendwise-aws-cloud-project](https://github.com/Amrit-3/spendwise-aws-cloud-project).

**Region:** `ap-south-1` (Mumbai)

**Live URL:** https://dgkz6jl1h1kqh.cloudfront.net

![Architecture](docs/architecture.jpg)

<details>
<summary>Text version of the architecture diagram</summary>

```text
                            USERS (web browser)
                                    |
          +-------------------------+-------------------------+
          | Static files (HTTPS)    | Sign up / Login         | API calls + Bearer JWT
          v                         v                         v
  +---------------+        +----------------+      +------------------------+
  | CloudFront    |        | Amazon Cognito |      | API Gateway HTTP API   |
  | (OAC + HTTPS) |        | User Pool      |      | (Cognito JWT Authorizer|
  +---------------+        +----------------+      |  + CORS)               |
          |                                        +------------------------+
          v                                                   |
  +------------------+                                        v
  | S3 Frontend      |                             +------------------------+
  | (Private bucket) |                             | 8 AWS Lambda Functions |
  +------------------+                             | (Python 3.12, arm64)   |
                                                   +------------------------+
                                                      /                  \
                                                     v                    v
                                          +------------------+   +------------------+
                                          | Amazon DynamoDB  |   | S3 Receipts      |
                                          | SpendWiseExpenses|   | (Private bucket) |
                                          | PK: userId       |   +------------------+
                                          | SK: expenseId    |            ^
                                          +------------------+            |
                                                                          |
   Browser ---- direct presigned POST (upload) / GET (view) --------------+
```

</details>

## Contents

- [Features](#features)
- [Architecture](#architecture)
- [AWS services used](#aws-services-used)
- [Project structure](#project-structure)
- [API reference](#api-reference)
- [Data model](#data-model)
- [Receipts](#receipts)
- [Authentication](#authentication)
- [Security](#security)
- [Monitoring and alerts](#monitoring-and-alerts)
- [CI/CD](#cicd)
- [Infrastructure as Code (SAM)](#infrastructure-as-code-sam)
- [Run and deploy](#run-and-deploy)
- [Testing and results](#testing-and-results)
- [Troubleshooting log](#troubleshooting-log)
- [Cost](#cost)
- [Screenshots](#screenshots)
- [Clean up](#clean-up)

## Features

- Expense create, read, update and delete
- Search by title or notes, filter by category and date range, sort by date, amount, title or category
- Dashboard with total, count, highest and average spending
- Charts: spending by category (doughnut) and monthly trend (bar)
- CSV export
- Receipt upload (JPG, PNG, PDF, max 5 MB) straight from the browser to a private S3 bucket
- Sign up, email confirmation, login, logout and automatic token refresh with Amazon Cognito
- Per-user data isolation
- Light and dark theme

## Architecture

The browser loads static files from a private S3 bucket (fronted by CloudFront with Origin Access Control). It signs in directly with Cognito, then calls API Gateway with the Cognito `IdToken` as a bearer token. API Gateway validates the JWT and invokes Lambda functions, which read and write DynamoDB. Receipts never pass through Lambda: Lambda only creates short-lived presigned URLs, and the browser talks to S3 directly.

**Request flow for `GET /expenses`:**

1. The browser signs in to Cognito and receives an `IdToken`. The `authFetch` helper refreshes it if it is within 60 seconds of expiry.
2. The browser calls API Gateway with `Authorization: Bearer <IdToken>`.
3. The JWT authorizer checks the issuer, audience, expiry and signature. An invalid or missing token returns `401 Unauthorized`.
4. API Gateway invokes `spendwise-get-expenses` (payload format 2.0).
5. Lambda reads the `sub` claim, queries DynamoDB with `userId = sub`, filters and sorts in Python, and returns JSON.

## AWS services used

| Service | Role in the project |
|---|---|
| AWS Lambda (Python 3.12, arm64) | 8 functions holding all backend logic |
| Amazon API Gateway (HTTP API) | REST routes, CORS, Cognito JWT authorizer |
| Amazon DynamoDB | `SpendWiseExpenses` table, on-demand (`PAY_PER_REQUEST`) |
| Amazon S3 | Private frontend bucket (`spendwise-frontend-132435`) and private receipts bucket (`spendwise-receipts-12345`), both SSE-S3 encrypted with Block Public Access on |
| Amazon CloudFront | HTTPS delivery of the frontend using Origin Access Control (`E3QX4TGXNU2MGK`, live at `https://dgkz6jl1h1kqh.cloudfront.net`) |
| Amazon Cognito | User pool for registration and login, JWT issuing |
| AWS IAM | Least-privilege Lambda roles, GitHub OIDC role |
| Amazon CloudWatch | 7-day Lambda logs, metrics and alarms |
| Amazon SNS | Email notifications for alarms (`spendwise-alerts`) |
| GitHub Actions | `pytest` and keyless deployment through OIDC |
| AWS SAM | Infrastructure as Code in `template.yml` |

Region: `ap-south-1` (Mumbai).

**Live URL:** https://dgkz6jl1h1kqh.cloudfront.net

## Project structure

```text
spendwise-serverless-aws/
├── .github/workflows/deploy.yml   # CI/CD: pytest + OIDC deploy to Lambda & S3
├── backend/
│   ├── common/
│   │   ├── __init__.py
│   │   ├── db.py                  # DynamoDB table, strict Cognito 'sub', to_api()
│   │   ├── responses.py           # JSON response + Decimal encoder
│   │   └── validation.py          # Field validation (ported from the Flask app)
│   ├── functions/
│   │   ├── __init__.py
│   │   ├── create_expense.py      # POST   /expenses
│   │   ├── get_expenses.py        # GET    /expenses (search, filter, sort)
│   │   ├── get_expense.py         # GET    /expenses/{id}
│   │   ├── update_expense.py      # PUT    /expenses/{id}
│   │   ├── delete_expense.py      # DELETE /expenses/{id} + receipt cleanup
│   │   ├── get_stats.py           # GET    /expenses/stats
│   │   ├── receipt_upload_url.py  # POST   /expenses/{id}/receipt (presigned POST)
│   │   └── receipt.py             # GET / PUT / DELETE /expenses/{id}/receipt
│   ├── tests/test_lambdas.py      # 5 pytest tests with a fake table and mock S3
│   └── requirements-dev.txt       # pytest, boto3 (local and CI testing only)
├── frontend/
│   ├── index.html                 # Dashboard + sign in / sign up / confirm UI
│   ├── style.css
│   ├── config.js                  # API URL + Cognito region and client ID
│   ├── auth.js                    # Cognito auth, token refresh, authFetch
│   └── script.js                  # Dashboard, charts, CSV, direct S3 upload
├── docs/
│   ├── architecture.svg
│   └── screenshots/
├── template.yml                   # AWS SAM template
└── README.md
```

Lambda already ships with `boto3`, so there is no `backend/requirements.txt`.

## API reference

All routes require `Authorization: Bearer <IdToken>`. Responses use the envelope `{ "status": "success" | "error", ... }`.

| Method | Path | Lambda | Description |
|---|---|---|---|
| GET | `/expenses` | `spendwise-get-expenses` | List with `search`, `category`, `start_date`, `end_date`, `sort_by`, `order`. Returns `count`, `total_amount`, `expenses` |
| POST | `/expenses` | `spendwise-create-expense` | Create an expense (`title`, `amount`, `category`, `date`, optional `notes`) |
| GET | `/expenses/stats` | `spendwise-get-stats` | Totals, category spending, monthly spending, recent expenses |
| GET | `/expenses/{id}` | `spendwise-get-expense` | Get one expense |
| PUT | `/expenses/{id}` | `spendwise-update-expense` | Update an expense |
| DELETE | `/expenses/{id}` | `spendwise-delete-expense` | Delete an expense and its receipt |
| POST | `/expenses/{id}/receipt` | `spendwise-receipt-upload-url` | Body `{ content_type, file_size }`, returns a presigned POST (`upload_url`, `fields`, `key`) |
| PUT | `/expenses/{id}/receipt` | `spendwise-receipt` | Body `{ receipt_key }`, saves the key after upload and replaces any old receipt |
| GET | `/expenses/{id}/receipt` | `spendwise-receipt` | Returns a short-lived download URL |
| DELETE | `/expenses/{id}/receipt` | `spendwise-receipt` | Removes the receipt |

Validation rules (ported from the Flask app): title is required and up to 150 characters, amount is above 0, category is required, date is `YYYY-MM-DD`, notes are optional and up to 1000 characters.

## Data model

Table `SpendWiseExpenses`, on-demand capacity:

| Key | Attribute | Value |
|---|---|---|
| Partition key | `userId` (String) | Cognito `sub` |
| Sort key | `expenseId` (String) | `uuid4()` |

Other attributes: `title`, `amount`, `category`, `date`, `notes`, `created_at`, `receipt_key`.

How the move from PostgreSQL changed the code:

| Flask + PostgreSQL | Serverless |
|---|---|
| `SERIAL` integer ID | UUID, returned to the frontend as `id` |
| `WHERE`, `LIKE`, `ORDER BY` | `Query(userId)` with Python filtering and sorting |
| `GROUP BY`, `SUM` | Aggregated in Python in `get_stats.py` |
| `REAL` amounts | `Decimal(str(round(float(amount), 2)))`, converted back to float for JSON |
| Single-user app | Every query is scoped by `userId`, so users cannot reach each other's items |

`Query` follows `LastEvaluatedKey`, so lists are not cut off at DynamoDB's 1 MB page limit.

## Receipts

1. The browser calls `POST /expenses/{id}/receipt` with `content_type` and `file_size`. Lambda only accepts `image/jpeg`, `image/png` and `application/pdf` up to 5 MB.
2. Lambda confirms the expense belongs to the user and returns a presigned POST for the key `receipts/<userId>/<expenseId>/<uuid>.<ext>`. The POST policy enforces the content type and `content-length-range` of 1 byte to 5 MB, and expires in 300 seconds.
3. The browser uploads the file directly to S3 with `FormData` (S3 replies `204 No Content`).
4. The browser calls `PUT /expenses/{id}/receipt` with the key. Lambda checks the key starts with `receipts/<userId>/<expenseId>/`, confirms the object exists with `head_object`, saves `receipt_key`, and deletes the old object if one existed.
5. Viewing a receipt uses a short-lived presigned GET URL. The bucket always stays private.

The S3 client is created with the regional endpoint and Signature Version 4, which avoids `307 Temporary Redirect` errors on presigned URLs.

## Authentication

- Cognito User Pool with an app client that has no client secret (`GenerateSecret: false`).
- Auth flows enabled: `ALLOW_USER_PASSWORD_AUTH` and `ALLOW_REFRESH_TOKEN_AUTH`.
- `frontend/auth.js` calls the Cognito API directly (`SignUp`, `ConfirmSignUp`, `ResendConfirmationCode`, `InitiateAuth`) and stores tokens in `localStorage`.
- API Gateway uses a JWT authorizer with the pool's issuer URL and the app client ID as audience.
- `get_user_id()` in `db.py` reads `requestContext.authorizer.jwt.claims.sub` and raises `PermissionError` if it is missing. There is no fallback user, so an unauthenticated invoke fails.

## Security

- Both S3 buckets block all public access and use SSE-S3 (`AES256`) encryption.
- The frontend bucket is readable only by CloudFront through Origin Access Control.
- Receipts are reachable only through presigned URLs scoped to the user's own key prefix.
- Separate inline policies grant Lambdas only what they need: DynamoDB `GetItem`, `PutItem`, `Query`, `UpdateItem`, `DeleteItem` on the one table, and S3 `PutObject`, `GetObject`, `DeleteObject` on the receipts bucket.
- No AWS credentials are stored in code. A secret scan (`grep` for access key patterns) over `backend/` and `frontend/` came back clean.
- GitHub Actions deploys with OIDC and temporary credentials, so no long-lived keys exist in GitHub secrets.
- API Gateway and S3 receipt CORS are restricted to `https://dgkz6jl1h1kqh.cloudfront.net`.

## Monitoring and alerts

- Lambda log groups (`/aws/lambda/<name>`) keep logs for 7 days.
- `spendwise-lambda-errors-alarm`: Lambda `Errors >= 1`, period 60 seconds, missing data treated as `notBreaching`.
- `spendwise-apigw-5xx-alarm`: API Gateway `5xx >= 1`, period 300 seconds, missing data treated as `notBreaching`.
- Both alarms publish to the SNS topic `spendwise-alerts`, which emails a confirmed subscriber.
- Alarm path tested by invoking a Lambda without a token, which raised `PermissionError`, moved the alarm to **In alarm** and sent an email.

## CI/CD

`.github/workflows/deploy.yml` runs on every push to `main`:

1. **test** job: `pytest backend/tests -v`.
2. **deploy** job: requests an OIDC token, assumes `spendwise-github-actions-role` with `sts:AssumeRoleWithWebIdentity`, packages `backend.zip`, updates all 8 Lambdas, runs `aws s3 sync frontend/ ... --delete`, and invalidates CloudFront when the repository variable `CLOUDFRONT_DISTRIBUTION_ID` is set.

The IAM role trusts the `token.actions.githubusercontent.com` provider (audience `sts.amazonaws.com`) and matches the exact `sub` claim of this repository on `main`.

## Infrastructure as Code (SAM)

`template.yml` defines the Lambda functions, HTTP API with the Cognito authorizer, DynamoDB table, S3 buckets, Cognito user pool and client, IAM policies (SAM policy templates such as `DynamoDBReadPolicy`, `DynamoDBCrudPolicy`, `S3WritePolicy`, `S3CrudPolicy`), alarm and SNS topic. It takes an `EnvName` parameter so a copy of the stack can sit beside the manual one.

Stack outputs: `ApiUrl`, `TableName`, `UserPoolId`, `UserPoolClientId`, `ReceiptsBucketName`, `FrontendBucketName`.

```bash
sam validate
sam build
sam deploy --guided      # stack name: spendwise-sam, region: ap-south-1
```

Recreating the stack from code proves the infrastructure is reproducible. Remove it with `sam delete --stack-name spendwise-sam --no-prompts`.

## Run and deploy

### Prerequisites

- Python 3.12 or newer, AWS CLI, AWS SAM CLI, Git
- An AWS account (the free tier is enough) and a GitHub account

### Run the frontend locally

Put your own API URL and Cognito IDs in `frontend/config.js`:

```js
window.APP_CONFIG = {
  API_BASE_URL: "https://<API_ID>.execute-api.ap-south-1.amazonaws.com",
  COGNITO_REGION: "ap-south-1",
  COGNITO_CLIENT_ID: "<CLIENT_ID>"
};
```

Then serve it:

```bash
python3 -m http.server 8080 --directory frontend
# open http://localhost:8080
```

### Run the tests

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements-dev.txt
pytest backend/tests -v
```

### Deploy

Option A: **SAM** (recommended), as shown above.

Option B: **manual build in the console**, in this order:

1. DynamoDB table `SpendWiseExpenses` (partition key `userId`, sort key `expenseId`, on-demand).
2. Package and upload the Lambdas:
   ```bash
   mkdir -p build
   cd backend && zip -r ../build/backend.zip common functions -x "*/__pycache__/*" "*.gitkeep" && cd ..
   unzip -l build/backend.zip   # common/ and functions/ must be at the top level
   ```
   Handlers use the form `functions.<file>.lambda_handler`. Set `TABLE_NAME` on every function and `RECEIPT_BUCKET` on the receipt functions and `spendwise-delete-expense`.
3. API Gateway HTTP API with the routes above and payload format 2.0.
4. Cognito user pool, app client, and the JWT authorizer on the API.
5. S3 buckets, CloudFront with Origin Access Control and default root object `index.html`.
6. IAM, CloudWatch alarms, SNS topic, then GitHub Actions with OIDC.

### Create a test user from the CLI

```bash
aws cognito-idp sign-up --client-id <CLIENT_ID> --username you@example.com --password 'YourPassword1'
aws cognito-idp admin-confirm-sign-up --user-pool-id <USER_POOL_ID> --username you@example.com
aws cognito-idp initiate-auth --auth-flow USER_PASSWORD_AUTH --client-id <CLIENT_ID> \
  --auth-parameters USERNAME=you@example.com,PASSWORD='YourPassword1'
```

Use single quotes around passwords that contain `!`, because zsh treats `!` inside double quotes as history expansion.

## Testing and results

**Unit tests:** `pytest backend/tests -v` passes 5 of 5 in 0.19 seconds.

| Test | Checks |
|---|---|
| `test_missing_sub_rejected` | `get_user_id({})` raises `PermissionError` |
| `test_create_validation_errors` | Bad input returns `400` |
| `test_crud_and_user_isolation` | Full CRUD, and a second user gets `404` for the first user's item |
| `test_search_filter_sort_and_stats` | Search, filter, sort and stats totals |
| `test_receipt_validation_and_lifecycle` | `.txt` rejected, upload, replace, view and delete |

**API tests with `curl`:**

| Request | Result |
|---|---|
| `GET /expenses` without a token | `401 Unauthorized` |
| `GET /expenses` with a valid `IdToken` | `200 OK` (first call 2.55 s cold start) |
| `GET /expenses` again | `200 OK` (0.074 s warm) |
| `POST /expenses` with invalid data | `400 Bad Request` |
| `GET /expenses/nonexistent-id` | `404 Not Found` |

Also verified: user data isolation, receipt upload, replacement and deletion, CSV export, charts, alarm email delivery, and a full stack redeploy with SAM.

## Troubleshooting log

Problems I hit while building this, and what fixed them.

| # | Problem | Cause | Fix |
|---|---|---|---|
| 1 | Clicked the wrong button in Lambda runtime settings | Two `Edit` buttons side by side | Used the first `Edit` to set the handler |
| 2 | IAM policy error on line 6 | Angle brackets left around the account ID | Removed `<` `>` completely |
| 3 | `AccessDeniedException` on `spendwise-get-expenses` | Function was created with a new default role | Switched to the shared role in Configuration, Permissions |
| 4 | `GET /expenses` returned stats JSON | Route attached to `spendwise-get-stats` | Re-attached `spendwise-get-expenses` |
| 5 | CORS error in the browser | `*` typed in the CORS field without clicking `Add` | Clicked `Add` so the value became a pill, then saved |
| 6 | Presigned URL pointed to the wrong bucket | Typo in `RECEIPT_BUCKET` | Corrected on all three functions |
| 7 | Browser kept sending old code, `400 Invalid JSON` | Cached `script.js` (`304`) | Disabled cache in DevTools, used a private window |
| 8 | CloudFront and CloudShell blocked | New-account verification in progress | Opened a Support ticket, tested the frontend locally on port 8080 |
| 9 | `brew install awscli aws-sam-cli` compiled llvm, rust and go | Homebrew had no prebuilt bottles for this Mac | Cancelled and used the official `.pkg` installers |
| 10 | GitHub OIDC `Not authorized to perform sts:AssumeRoleWithWebIdentity` | The token `sub` contains unique owner and repo IDs | Printed the decoded token claims and copied the exact `sub` into the trust policy |
| 11 | `sam build` looked for Python 3.12 | An empty `backend/requirements.txt` triggered `PythonPipBuilder` | Deleted the file; SAM uses `CopySource` |
| 12 | `SAM_TOKEN` was empty after the login command | `!` inside double quotes triggered zsh history expansion | Used single quotes for the password |

Lessons: read section titles in the console carefully, test every route's response body and not just the status code, and inspect real logs, tokens and payloads instead of guessing.

## Cost

Designed to stay inside the AWS Free Tier with near-zero idle cost.

| Service | Pricing model | Notes |
|---|---|---|
| Lambda | Per request and duration | Always-free monthly allowance covers personal use |
| DynamoDB | On-demand, per request | No idle cost |
| API Gateway HTTP API | Per million requests | Cheaper than REST API |
| S3 and CloudFront | Storage and transfer | Small static site and small receipts |
| Cognito | Per monthly active user | Large free allowance |
| CloudWatch and SNS | Logs, alarms, email | Within free limits at this scale, 7-day log retention |

Savings compared with Project 1: no always-on EC2 servers, no RDS database instance, no ALB, and no NAT Gateway, so idle cost drops from ~$45–$65/month to pennies. Choices that avoid extra charges: SSE-S3 instead of KMS keys, no WAF, no SMS MFA.

## Screenshots

Add your screenshots to `docs/screenshots/` and link them here (remember to redact any account IDs/tokens):

- ![Dashboard](docs/screenshots/dashboard.png) Dashboard
- ![Login](docs/screenshots/login.png) Sign in screen
- ![DynamoDB](docs/screenshots/dynamodb.png) DynamoDB table
- ![API Gateway](docs/screenshots/api-gateway.png) API Gateway routes and authorizer
- ![CloudWatch](docs/screenshots/cloudwatch.png) CloudWatch alarms
- ![GitHub Actions](docs/screenshots/github-actions.png) Successful pipeline run

## Clean up

To avoid charges after you finish:

```bash
sam delete --stack-name spendwise-sam --no-prompts
```

Then delete the resources created by hand: the Lambda functions and their roles (`spendwise-create-expense-role-...`), `spendwise-api`, the `SpendWiseExpenses` table, the Cognito user pool, both S3 buckets (empty them first), any CloudFront distribution, the CloudWatch alarms, the `spendwise-alerts` SNS topic, and `spendwise-github-actions-role`. Confirm in the Billing console that nothing is still running.

## License

MIT. See the `LICENSE` file.

## Author

Amrit, [github.com/Amrit-3](https://github.com/Amrit-3)