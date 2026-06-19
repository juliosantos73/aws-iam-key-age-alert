# aws-iam-key-age-alert

🌐 [English](README.md) | [Português](README.pt-BR.md)

![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)
![Python 3.12](https://img.shields.io/badge/Python-3.12-blue?logo=python)
![AWS Lambda](https://img.shields.io/badge/AWS-Lambda-orange?logo=amazon-aws)

Uma função AWS Lambda que **audita a idade das access keys IAM** e envia alertas via SNS quando alguma chave ativa ultrapassa os limites configurados. Suporta dois níveis de severidade: **warning** e **critical**.

---

## Como funciona

```
EventBridge (cron semanal) ──► Lambda ──► list_users (todos os usuários IAM)
                                      │       └── list_access_keys por usuário
                                      │               └── verifica idade da chave
                                      │
                                      └── (se idade >= WARNING_DAYS ou CRITICAL_DAYS)
                                              └──► SNS Topic ──► E-mail
```

> As diretrizes de segurança da AWS e do NIST recomendam rotacionar access keys a cada **90 dias**.

---

## Funcionalidades

- Audita **todos os usuários IAM** e suas access keys ativas
- Dois níveis de severidade configuráveis: **warning** (padrão: 90 dias) e **critical** (padrão: 120 dias)
- Resultados ordenados por idade — chaves mais antigas aparecem primeiro
- Ignora chaves inativas/desabilitadas
- Logs JSON estruturados — compatíveis com CloudWatch Insights
- Modo dry run — lista chaves antigas sem enviar notificações
- Retry adaptativo via botocore

---

## Pré-requisitos

- Uma conta AWS
- Python 3.12+ (somente para desenvolvimento local)
- AWS CLI configurado (opcional)

---

## 1. Criar o tópico SNS

```bash
TOPIC_ARN=$(aws sns create-topic --name iam-key-alert --query TopicArn --output text)
aws sns subscribe --topic-arn "$TOPIC_ARN" --protocol email --notification-endpoint seu@email.com
echo "Topic ARN: $TOPIC_ARN"
```

---

## 2. Criar o IAM execution role

**Policy document** — salve como `iam-key-alert-policy.json`:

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
      "Resource": "<arn-do-seu-topico-sns>"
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

## 3. Deploy da função Lambda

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

## 4. Configurar a regra do EventBridge

Uma verificação semanal é suficiente para alertas de rotação de chaves.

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

## Configuração

| Variável            | Padrão   | Descrição                                                      |
|---------------------|----------|----------------------------------------------------------------|
| `KEY_WARNING_DAYS`  | `90`     | Dias a partir dos quais a chave gera alerta de **warning**     |
| `KEY_CRITICAL_DAYS` | `120`    | Dias a partir dos quais a chave gera alerta de **critical**    |
| `SNS_TOPIC_ARN`     | _(vazio)_| ARN do tópico SNS para notificações por e-mail                 |
| `DRY_RUN`           | `false`  | Defina como `true` para listar chaves sem enviar notificações  |

---

## Testes

```bash
aws lambda invoke \
  --function-name iam-key-age-alert \
  --payload '{"dry_run":true}' \
  --cli-binary-format raw-in-base64-out \
  response.json && cat response.json
```

---

## Exemplo de resposta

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

## Desenvolvimento local

```bash
pip install -r requirements-dev.txt
python -c "from lambda_function import lambda_handler; print(lambda_handler({'dry_run': True}, None))"
```

---

## Contribuindo

1. Faça um fork do repositório
2. Crie uma branch: `git checkout -b feature/sua-feature`
3. Faça commit, push e abra um Pull Request

---

## Licença

[MIT](LICENSE) — © Júlio César Santos
