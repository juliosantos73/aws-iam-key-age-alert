# aws-iam-key-age-alert

🌐 [English](README.md) | [Português](README.pt-BR.md)

![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)
![Python 3.12](https://img.shields.io/badge/Python-3.12-blue?logo=python)
![AWS Lambda](https://img.shields.io/badge/AWS-Lambda-orange?logo=amazon-aws)

An AWS Lambda function that **audits IAM access key ages** and sends alerts via SNS when any active key exceeds the configured thresholds. Supports two severity levels: **warning** and **critical**.

---

## How it works

```
EventBridge (weekly cron) ──► Lambda ──► list_users (all IAM users)
                                     │       └── list_access_keys per user
                                     │               └── check key age
                                     │
                                     └── (if key age >= WARNING_DAYS or CRITICAL_DAYS)
                                             └──► SNS Topic ──► Email
```

> AWS and NIST security guidelines recommend rotating IAM access keys every **90 days**.

---

## Features

- Audits **all IAM users** and their active access keys
- Two configurable severity levels: **warning** (default 90 days) and **critical** (default 120 days)
- Results sorted by age — oldest keys listed first
- Skips inactive/disabled keys
- Structured JSON logs — compatible with CloudWatch Insights
- Dry run mode — lists old keys without sending notifications
- Adaptive retry — handles AWS API throttling automatically

---

## Prerequisites

- An AWS account
- Python 3.12+ (for local development only)
- AWS CLI configured (optional)

---

## 1. Create the SNS topic

```bash
TOPIC_ARN=$(aws sns create-topic --name iam-key-alert --query TopicArn --output text)
aws sns subscribe --topic-arn "$TOPIC_ARN" --protocol email --notification-endpoint your@email.com
echo "Topic ARN: $TOPIC_ARN"
```

---

## 2. Create the IAM execution role

**Policy document** — save as `iam-key-alert-policy.json`:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": ["iam:ListUsers", "iam:ListAccessKeys"],
      "Resource": "*"
    },
    {
      "Effect": "Allow",
      "Action": ["sns:Publish"],
      "Resource": "<your-sns-topic-arn>"
    },
    {
      "Effect": "Allow",
      "Action": ["logs:CreateLogGroup", "logs:CreateLogStream", "logs:PutLogEvents"],
      "Resource": "arn:aws:logs:*:*:*"
    }
  ]
}
```

```bash
aws iam create-role --role-name iam-key-alert-role \
  --assume-role-policy-document '{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Principal":{"Service":"lambda.amazonaws.com"},"Action":"sts:AssumeRole"}]}'

aws iam put-role-policy --role-name iam-key-alert-role \
  --policy-name iam-key-alert-policy --policy-document file://iam-key-alert-policy.json
```

---

## 3. Deploy the Lambda function

```bash
zip lambda_function.zip lambda_function.py
ROLE_ARN=$(aws iam get-role --role-name iam-key-alert-role --query Role.Arn --output text)

aws lambda create-function \
  --function-name iam-key-age-alert \
  --runtime python3.12 --role "$ROLE_ARN" \
  --handler lambda_function.lambda_handler \
  --zip-file fileb://lambda_function.zip --timeout 60
```

---

## 4. Configure the EventBridge rule

A weekly check is recommended — daily is unnecessary for key rotation alerts.

```bash
LAMBDA_ARN=$(aws lambda get-function --function-name iam-key-age-alert --query Configuration.FunctionArn --output text)

aws events put-rule --name IAMKeyAgeAlert \
  --schedule-expression "cron(0 9 ? * MON *)" --state ENABLED

aws events put-targets --rule IAMKeyAgeAlert --targets "Id=1,Arn=$LAMBDA_ARN"

aws lambda add-permission --function-name iam-key-age-alert \
  --statement-id AllowEventBridge --action lambda:InvokeFunction \
  --principal events.amazonaws.com \
  --source-arn $(aws events describe-rule --name IAMKeyAgeAlert --query RuleArn --output text)
```

---

## Configuration

| Variable            | Default | Description                                                  |
|---------------------|---------|--------------------------------------------------------------|
| `KEY_WARNING_DAYS`  | `90`    | Days after which a key triggers a **warning** alert          |
| `KEY_CRITICAL_DAYS` | `120`   | Days after which a key triggers a **critical** alert         |
| `SNS_TOPIC_ARN`     | _(none)_| SNS topic ARN for email notifications                        |
| `DRY_RUN`           | `false` | Set to `true` to log findings without sending notifications  |

---

## Testing

```bash
aws lambda invoke \
  --function-name iam-key-age-alert \
  --payload '{"dry_run":true}' \
  --cli-binary-format raw-in-base64-out \
  response.json && cat response.json
```

---

## Example response

```json
{
  "result": "alert",
  "dry_run": false,
  "old_keys": [
    { "username": "deploy-user", "key_id": "AKIA...", "age_days": 135, "severity": "critical" },
    { "username": "ci-bot",      "key_id": "AKIA...", "age_days": 97,  "severity": "warning"  }
  ]
}
```

---

## Monitoring

```
fields @timestamp, old_keys.0.username, old_keys.0.age_days, old_keys.0.severity
| filter ispresent(old_keys)
| sort @timestamp desc
```

---

## Local development

```bash
pip install -r requirements-dev.txt
python -c "from lambda_function import lambda_handler; print(lambda_handler({'dry_run': True}, None))"
```

---

## Contributing

1. Fork the repository
2. Create a branch: `git checkout -b feature/your-feature`
3. Commit and push, then open a Pull Request

---

## License

[MIT](LICENSE) — © Júlio César Santos

