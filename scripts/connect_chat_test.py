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
from botocore.exceptions import BotoCoreError, ClientError

EVENT_PREFIX = 'application/vnd.amazonaws.connect.event.'
ZERO_WIDTH = '[\u200b-\u200d\u2060\ufeff]'
AWS_ERRORS = (ClientError, BotoCoreError)


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--instance', required=True, help='Connect instance ID')
    parser.add_argument('--region', default=None, help='AWS Region (default: your AWS config)')
    parser.add_argument('--flow', required=True, help='Contact flow ID')
    parser.add_argument('--say', action='append', default=[],
                        help='Customer turn, in order (repeatable). "@code:<key>" reads a code from --code-table')
    parser.add_argument('--attr', action='append', default=[], help='Contact attribute key=value to start with')
    parser.add_argument('--first-wait', type=float, default=25, help='Seconds to wait for the greeting')
    parser.add_argument('--turn-wait', type=float, default=40, help='Max seconds to wait per reply')
    parser.add_argument('--settle', type=float, default=4, help='Quiet seconds that end a reply')
    parser.add_argument('--expect-reply', action='append', default=[], help='Substring expected in some reply')
    parser.add_argument('--forbid-reply', action='append', default=[], help='Substring that must not appear')
    parser.add_argument('--expect-attr', action='append', default=[],
                        help='key=value on contact or segment attributes')
    parser.add_argument('--expect-queue', help='Queue name the contact must end up in')
    parser.add_argument('--expect-ended', action='store_true', help='Flow must disconnect the chat')
    parser.add_argument('--code-table', help='DynamoDB table holding verification codes (for @code turns)')
    parser.add_argument('--code-key', default='CustomerID', help='Partition key name in --code-table')
    parser.add_argument('--code-field', default='Code', help='Attribute holding the code in --code-table')
    return parser.parse_args()


class ChatTest:
    """One chat contact: start, converse, read the outcome, always clean up."""

    def __init__(self, args):
        self.args = args
        self.session = boto3.session.Session(region_name=args.region)
        self.connect = self.session.client('connect')
        self.participant = self.session.client('connectparticipant')
        self.contact_id = None
        self.socket = None
        self.token = None
        self.replies = []
        self.ended = False
        self.failures = []

    def start(self):
        attributes = dict(kv.split('=', 1) for kv in self.args.attr)
        started = self.connect.start_chat_contact(
            InstanceId=self.args.instance, ContactFlowId=self.args.flow, Attributes=attributes,
            ParticipantDetails={'DisplayName': 'Test customer'}, SupportedMessagingContentTypes=['text/plain'])
        self.contact_id = started['ContactId']
        print(f'contact {self.contact_id}')
        connection = self.participant.create_participant_connection(
            ParticipantToken=started['ParticipantToken'], Type=['WEBSOCKET', 'CONNECTION_CREDENTIALS'])
        self.token = connection['ConnectionCredentials']['ConnectionToken']
        self.socket = websocket.create_connection(connection['Websocket']['Url'])
        self.socket.send(json.dumps({'topic': 'aws/subscribe', 'content': {'topics': ['aws/chat']}}))
        self.socket.settimeout(1)

    def listen(self, max_wait):
        deadline, last_reply = time.time() + max_wait, None
        while time.time() < deadline:
            if last_reply and time.time() - last_reply > self.args.settle:
                return
            try:
                raw = self.socket.recv()
            except websocket.WebSocketTimeoutException:
                continue  # expected: no message in the last second
            try:
                message = json.loads(raw)
                item = json.loads(message['content']) if message.get('topic') == 'aws/chat' else None
            except (json.JSONDecodeError, KeyError, TypeError) as error:
                print(f'(ignored unreadable websocket message: {type(error).__name__})')
                continue
            if item is None:
                continue
            content_type = item.get('ContentType', '')
            if 'chatended' in content_type:
                self.ended = True
                print('== chat ended by the flow')
                return
            if content_type.startswith(EVENT_PREFIX) or item.get('ParticipantRole') == 'CUSTOMER':
                continue
            if item.get('Type') in ('MESSAGE', 'ATTACHMENT'):
                text = item.get('Content') or json.dumps(item.get('Attachments'))
                who = item.get('DisplayName') or item.get('ParticipantRole')
                print(f'BOT [{who}]: {text}')
                self.replies.append(text)
                last_reply = time.time()

    def read_code(self, key):
        if not self.args.code_table:
            raise ValueError('@code turns need --code-table')
        item = self.session.client('dynamodb').get_item(
            TableName=self.args.code_table, Key={self.args.code_key: {'S': key}}).get('Item', {})
        return item.get(self.args.code_field, {}).get('S', '000000')

    def converse(self):
        self.listen(self.args.first_wait)
        for turn in self.args.say:
            if self.ended:
                break
            if turn.startswith('@code:'):
                turn = self.read_code(turn.split(':', 1)[1])
            print(f'ME: {turn}')
            try:
                self.participant.send_message(ConnectionToken=self.token, ContentType='text/plain', Content=turn)
            except self.participant.exceptions.AccessDeniedException:
                print('(chat already ended, remaining turns skipped)')
                self.ended = True
                break
            self.listen(self.args.turn_wait)

    def check_outcome(self):
        time.sleep(3)
        args = self.args
        contact = self.connect.describe_contact(InstanceId=args.instance, ContactId=self.contact_id)['Contact']
        queue_id = (contact.get('QueueInfo') or {}).get('Id')
        queue_name = None
        if queue_id:
            queue_name = self.connect.describe_queue(InstanceId=args.instance, QueueId=queue_id)['Queue']['Name']
        contact_attributes = self.connect.get_contact_attributes(
            InstanceId=args.instance, InitialContactId=self.contact_id).get('Attributes', {})
        segment = {key: value.get('ValueString') for key, value in (contact.get('SegmentAttributes') or {}).items()
                   if not key.startswith('connect:')}
        # The chatended event is not always delivered before we stop listening: trust the contact record.
        if contact.get('DisconnectReason') == 'CONTACT_FLOW_DISCONNECT':
            self.ended = True
        print(f'queue: {queue_name} | disconnect: {contact.get("DisconnectReason")}')
        print(f'contact attributes: {json.dumps(contact_attributes, ensure_ascii=False)}')
        print(f'segment attributes: {json.dumps(segment, ensure_ascii=False)}')

        joined = re.sub(ZERO_WIDTH, '', '\n'.join(self.replies)).lower()
        self.failures += [f'reply missing "{s}"' for s in args.expect_reply if s.lower() not in joined]
        self.failures += [f'reply contains forbidden "{s}"' for s in args.forbid_reply if s.lower() in joined]
        for pair in args.expect_attr:
            key, expected = pair.split('=', 1)
            got = contact_attributes.get(key, segment.get(key))
            if got != expected:
                self.failures.append(f'attribute {key}={got!r}, expected {expected!r}')
        if args.expect_queue and queue_name != args.expect_queue:
            self.failures.append(f'queue {queue_name!r}, expected {args.expect_queue!r}')
        if args.expect_ended and not self.ended:
            self.failures.append('chat was not ended by the flow')
        if not self.replies:
            self.failures.append('no reply at all (empty message, wrong flow, or voice-only block)')

    def cleanup(self):
        if self.socket is not None:
            try:
                self.socket.close()
            except websocket.WebSocketException as error:
                print(f'(websocket close failed: {type(error).__name__})')
        if self.contact_id and not self.ended:
            try:
                self.connect.stop_contact(InstanceId=self.args.instance, ContactId=self.contact_id)
            except self.connect.exceptions.ContactNotFoundException:
                pass  # already ended on the service side
            except AWS_ERRORS as error:
                message = f'cleanup failed: contact {self.contact_id} may still be open ({type(error).__name__})'
                print(message)
                self.failures.append(message)


def main():
    test = ChatTest(parse_args())
    try:
        test.start()
        test.converse()
        test.check_outcome()
    except AWS_ERRORS as error:
        test.failures.append(f'AWS call failed: {error}')
    except websocket.WebSocketException as error:
        test.failures.append(f'websocket failed: {type(error).__name__}: {error}')
    except ValueError as error:
        test.failures.append(str(error))
    finally:
        test.cleanup()

    print('PASS' if not test.failures else 'FAIL\n  - ' + '\n  - '.join(test.failures))
    sys.exit(1 if test.failures else 0)


if __name__ == '__main__':
    main()
