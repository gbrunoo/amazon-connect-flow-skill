# /// script
# dependencies = ["boto3", "websocket-client"]
# ///
"""Headless chat test for an Amazon Connect Customer contact flow.

Example code, provided as is (see DISCLAIMER.md). It starts a real chat contact in your
instance: run it against a test flow, not a production line.

Starts a chat into a flow, sends the customer turns in order, prints the bot and agent
replies, then prints what landed on the contact (queue, disconnect reason, contact
attributes, segment attributes). Exits 1 if any --expect check fails.

    uv run scripts/connect_chat_test.py --instance <instance-id> --flow <flow-id> \\
        --say "Hello" --say "What are your opening hours?" \\
        --expect-reply "open" --expect-ended

IAM: connect:StartChatContact, DescribeContact, DescribeQueue, GetContactAttributes,
StopContact; connectparticipant:CreateParticipantConnection, SendMessage; and
dynamodb:GetItem on the code table if you use @code turns.

Rules learned the hard way:
- A chat flow only starts once the customer WebSocket subscribes to aws/chat.
- The customer connection must NOT pass ConnectParticipant (ValidationException).
- Voice-only blocks (DTMF, Store customer input) take the Error branch on chat.
"""
import argparse
import json
import re
import sys
import time

import boto3
import websocket

EVENT_PREFIX = 'application/vnd.amazonaws.connect.event.'
ZERO_WIDTH = '[\u200b-\u200d\u2060\ufeff]'


def main():
    p = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    p.add_argument('--instance', required=True, help='Connect instance ID')
    p.add_argument('--region', default=None, help='AWS Region (default: your AWS config)')
    p.add_argument('--flow', required=True, help='Contact flow ID')
    p.add_argument('--say', action='append', default=[],
                   help='Customer turn, in order (repeatable). "@code:<key>" reads a code from --code-table')
    p.add_argument('--attr', action='append', default=[], help='Contact attribute key=value to start with')
    p.add_argument('--first-wait', type=float, default=25, help='Seconds to wait for the greeting')
    p.add_argument('--turn-wait', type=float, default=40, help='Max seconds to wait per reply')
    p.add_argument('--settle', type=float, default=4, help='Quiet seconds that end a reply')
    p.add_argument('--expect-reply', action='append', default=[], help='Substring expected in some reply')
    p.add_argument('--forbid-reply', action='append', default=[], help='Substring that must not appear')
    p.add_argument('--expect-attr', action='append', default=[], help='key=value on contact or segment attributes')
    p.add_argument('--expect-queue', help='Queue name the contact must end up in')
    p.add_argument('--expect-ended', action='store_true', help='Flow must disconnect the chat')
    p.add_argument('--code-table', help='DynamoDB table holding verification codes (for @code turns)')
    p.add_argument('--code-key', default='CustomerID', help='Partition key name in --code-table')
    p.add_argument('--code-field', default='Code', help='Attribute holding the code in --code-table')
    a = p.parse_args()

    session = boto3.session.Session(region_name=a.region)
    connect = session.client('connect')
    part = session.client('connectparticipant')

    attrs = dict(kv.split('=', 1) for kv in a.attr)
    start = connect.start_chat_contact(
        InstanceId=a.instance, ContactFlowId=a.flow, Attributes=attrs,
        ParticipantDetails={'DisplayName': 'Test customer'}, SupportedMessagingContentTypes=['text/plain'])
    contact_id = start['ContactId']
    conn = part.create_participant_connection(
        ParticipantToken=start['ParticipantToken'], Type=['WEBSOCKET', 'CONNECTION_CREDENTIALS'])
    token = conn['ConnectionCredentials']['ConnectionToken']
    ws = websocket.create_connection(conn['Websocket']['Url'])
    ws.send(json.dumps({'topic': 'aws/subscribe', 'content': {'topics': ['aws/chat']}}))
    ws.settimeout(1)
    print(f'contact {contact_id}')

    replies, ended = [], False

    def listen(max_wait):
        nonlocal ended
        deadline, last = time.time() + max_wait, None
        while time.time() < deadline:
            if last and time.time() - last > a.settle:
                return
            try:
                msg = json.loads(ws.recv())
            except Exception:
                continue
            if msg.get('topic') != 'aws/chat':
                continue
            item = json.loads(msg['content'])
            ctype = item.get('ContentType', '')
            if 'chatended' in ctype:
                ended = True
                print('== chat ended by the flow')
                return
            if ctype.startswith(EVENT_PREFIX) or item.get('ParticipantRole') == 'CUSTOMER':
                continue
            if item.get('Type') in ('MESSAGE', 'ATTACHMENT'):
                text = item.get('Content') or json.dumps(item.get('Attachments'))
                who = item.get('DisplayName') or item.get('ParticipantRole')
                print(f'BOT [{who}]: {text}')
                replies.append(text)
                last = time.time()

    listen(a.first_wait)
    for turn in a.say:
        if ended:
            break
        if turn.startswith('@code:'):
            if not a.code_table:
                sys.exit('@code turns need --code-table')
            key = turn.split(':', 1)[1]
            item = session.client('dynamodb').get_item(
                TableName=a.code_table, Key={a.code_key: {'S': key}}).get('Item', {})
            turn = item.get(a.code_field, {}).get('S', '000000')
        print(f'ME: {turn}')
        try:
            part.send_message(ConnectionToken=token, ContentType='text/plain', Content=turn)
        except part.exceptions.AccessDeniedException:
            print('(chat already ended, remaining turns skipped)')
            ended = True
            break
        listen(a.turn_wait)

    time.sleep(3)
    c = connect.describe_contact(InstanceId=a.instance, ContactId=contact_id)['Contact']
    queue_id = (c.get('QueueInfo') or {}).get('Id')
    queue_name = None
    if queue_id:
        queue_name = connect.describe_queue(InstanceId=a.instance, QueueId=queue_id)['Queue']['Name']
    contact_attrs = connect.get_contact_attributes(
        InstanceId=a.instance, InitialContactId=contact_id).get('Attributes', {})
    segment = {k: v.get('ValueString') for k, v in (c.get('SegmentAttributes') or {}).items()
               if not k.startswith('connect:')}
    # The chatended event is not always delivered before we stop listening: trust the contact record.
    if c.get('DisconnectReason') == 'CONTACT_FLOW_DISCONNECT':
        ended = True
    print(f'queue: {queue_name} | disconnect: {c.get("DisconnectReason")}')
    print(f'contact attributes: {json.dumps(contact_attrs, ensure_ascii=False)}')
    print(f'segment attributes: {json.dumps(segment, ensure_ascii=False)}')

    if not ended:
        try:
            connect.stop_contact(InstanceId=a.instance, ContactId=contact_id)
        except Exception:
            pass

    failures = []
    joined = re.sub(ZERO_WIDTH, '', '\n'.join(replies)).lower()
    failures += [f'reply missing "{s}"' for s in a.expect_reply if s.lower() not in joined]
    failures += [f'reply contains forbidden "{s}"' for s in a.forbid_reply if s.lower() in joined]
    for kv in a.expect_attr:
        k, v = kv.split('=', 1)
        got = contact_attrs.get(k, segment.get(k))
        if got != v:
            failures.append(f'attribute {k}={got!r}, expected {v!r}')
    if a.expect_queue and queue_name != a.expect_queue:
        failures.append(f'queue {queue_name!r}, expected {a.expect_queue!r}')
    if a.expect_ended and not ended:
        failures.append('chat was not ended by the flow')
    if not replies:
        failures.append('no reply at all (empty message, wrong flow, or voice-only block)')

    print('PASS' if not failures else 'FAIL\n  - ' + '\n  - '.join(failures))
    sys.exit(1 if failures else 0)


if __name__ == '__main__':
    main()
