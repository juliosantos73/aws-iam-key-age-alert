import json
import logging
import os
import traceback
from datetime import datetime, timezone

import boto3
from botocore.config import Config

SNS_TOPIC_ARN = os.environ.get('SNS_TOPIC_ARN', '')
KEY_WARNING_DAYS = int(os.environ.get('KEY_WARNING_DAYS', '90'))
KEY_CRITICAL_DAYS = int(os.environ.get('KEY_CRITICAL_DAYS', '120'))
DRY_RUN = os.environ.get('DRY_RUN', 'false').lower() == 'true'

logger = logging.getLogger()
logger.setLevel(logging.INFO)
BOTO_CONFIG = Config(retries={'max_attempts': 3, 'mode': 'adaptive'})


def get_old_keys() -> list[dict]:
    iam = boto3.client('iam', config=BOTO_CONFIG)
    paginator = iam.get_paginator('list_users')
    now = datetime.now(timezone.utc)
    old_keys = []

    for page in paginator.paginate():
        for user in page['Users']:
            username = user['UserName']
            try:
                keys = iam.list_access_keys(UserName=username)['AccessKeyMetadata']
                for key in keys:
                    if key['Status'] != 'Active':
                        continue
                    age_days = (now - key['CreateDate']).days
                    if age_days < KEY_WARNING_DAYS:
                        continue
                    severity = 'critical' if age_days >= KEY_CRITICAL_DAYS else 'warning'
                    old_keys.append({
                        'username': username,
                        'key_id': key['AccessKeyId'],
                        'age_days': age_days,
                        'severity': severity,
                    })
            except Exception:
                logger.error(json.dumps({'username': username, 'error': traceback.format_exc()}))

    return sorted(old_keys, key=lambda k: k['age_days'], reverse=True)


def build_message(old_keys: list[dict]) -> str:
    critical = [k for k in old_keys if k['severity'] == 'critical']
    warning = [k for k in old_keys if k['severity'] == 'warning']
    lines = [
        f"IAM Access Key Age Alert",
        f"",
        f"{len(old_keys)} key(s) require attention — {len(critical)} critical, {len(warning)} warning:",
        "",
    ]
    for k in old_keys:
        lines.append(f"  [{k['severity'].upper()}] {k['username']} — {k['key_id']} is {k['age_days']} days old")
    lines += [
        "",
        f"Thresholds — Warning: {KEY_WARNING_DAYS} days | Critical: {KEY_CRITICAL_DAYS} days",
        "Recommended action: rotate keys immediately.",
    ]
    return '\n'.join(lines)


def lambda_handler(event: dict, context) -> dict:
    dry_run = bool(event.get('dry_run', DRY_RUN))
    logger.info(json.dumps({
        'dry_run': dry_run,
        'warning_days': KEY_WARNING_DAYS,
        'critical_days': KEY_CRITICAL_DAYS,
    }))

    old_keys = get_old_keys()
    logger.info(json.dumps({'old_keys_found': len(old_keys), 'keys': old_keys}))

    if not old_keys:
        return {'statusCode': 200, 'body': json.dumps({'result': 'no_old_keys'})}

    if not dry_run and SNS_TOPIC_ARN:
        critical_count = sum(1 for k in old_keys if k['severity'] == 'critical')
        try:
            sns = boto3.client('sns', config=BOTO_CONFIG)
            sns.publish(
                TopicArn=SNS_TOPIC_ARN,
                Subject=f"IAM Key Age Alert — {len(old_keys)} key(s), {critical_count} critical",
                Message=build_message(old_keys),
            )
            logger.info(json.dumps({'notification': 'sns', 'topic': SNS_TOPIC_ARN}))
        except Exception:
            logger.error(json.dumps({'notification': 'sns', 'error': traceback.format_exc()}))

    return {
        'statusCode': 200,
        'body': json.dumps({'result': 'alert', 'dry_run': dry_run, 'old_keys': old_keys}),
    }
