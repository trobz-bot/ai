# Copyright 2025 Dixmit
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from unittest import mock

from odoo.fields import Domain
from odoo.tests import common, new_test_user


class TestChatter(common.TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(
            context=dict(
                cls.env.context,
                mail_create_nosubscribe=True,
                tracking_disable=True,
            )
        )
        cls.bridge = cls.env["ai.bridge"].create(
            {
                "name": "Test Bridge",
                "model_id": cls.env.ref("base.model_res_partner").id,
                "url": "https://example.com/api",
                "auth_type": "none",
                "usage": "chatter",
                "payload_type": "chatter",
                "result_kind": "immediate",
                # We will use the immediate result_kind to simplify the test
                "result_type": "message",
            }
        )
        cls.ai_user = new_test_user(
            cls.env,
            login="test-chatter-user",
            groups="base.group_user",
        )
        cls.ai_user.write({"ai_bridge_id": cls.bridge.id})
        cls.user = new_test_user(
            cls.env,
            login="test-chatter-user-2",
            groups="base.group_user",
        )
        cls.chat = (
            cls.env["discuss.channel"]
            .with_user(cls.user.id)
            .create(
                {
                    "name": "Test Channel",
                    "channel_type": "chat",
                    "channel_member_ids": [
                        (0, 0, {"partner_id": cls.ai_user.partner_id.id}),
                        (0, 0, {"partner_id": cls.user.partner_id.id}),
                    ],
                }
            )
        )
        cls.channel = cls.env["discuss.channel"].create(
            {
                "name": "Main Channel",
                "channel_type": "channel",
                "channel_member_ids": [
                    (0, 0, {"partner_id": cls.ai_user.partner_id.id}),
                    (0, 0, {"partner_id": cls.user.partner_id.id}),
                    (0, 0, {"partner_id": cls.env.user.partner_id.id}),
                ],
            }
        )

    def test_prepare_payload_chatter(self):
        message = self.env["mail.message"].create(
            {
                "model": "discuss.channel",
                "res_id": self.channel.id,
                "body": "Payload body",
                "message_type": "comment",
                "author_id": self.user.partner_id.id,
                "subject": "Payload subject",
            }
        )

        payload = self.bridge._prepare_payload_chatter(record=message)

        self.assertEqual(payload["message"]["res_id"], self.channel.id)
        self.assertEqual(payload["message"]["model"], "discuss.channel")
        self.assertEqual(payload["message"]["body"], "Payload body")
        self.assertEqual(payload["message"]["author_id"], self.user.partner_id.id)
        self.assertEqual(payload["message"]["author_name"], self.user.partner_id.name)
        self.assertEqual(payload["message"]["subject"], "Payload subject")
        self.assertEqual(payload["message"]["attachment_ids"], [])
        self.assertFalse(payload["message"]["parent_id"])
        self.assertIsInstance(payload["message"]["date"], str)

    def test_user_status(self):
        self.assertEqual("online", self.ai_user.partner_id.im_status)
        self.assertEqual("offline", self.user.partner_id.im_status)
        self.assertEqual("online", self.ai_user.im_status)
        self.assertEqual("offline", self.user.im_status)

        partners_online = self.env["res.partner"].search(
            Domain("id", "in", [self.ai_user.partner_id.id, self.user.partner_id.id])
            & Domain("im_status", "=", "online")
        )
        self.assertSetEqual(set(partners_online.ids), {self.ai_user.partner_id.id})

        partners_not_online = self.env["res.partner"].search(
            Domain("id", "in", [self.ai_user.partner_id.id, self.user.partner_id.id])
            & Domain("im_status", "!=", "online")
        )
        self.assertSetEqual(set(partners_not_online.ids), {self.user.partner_id.id})

        users_online = self.env["res.users"].search(
            Domain("id", "in", [self.ai_user.id, self.user.id])
            & Domain("im_status", "=", "online")
        )
        self.assertSetEqual(set(users_online.ids), {self.ai_user.id})

        users_not_online = self.env["res.users"].search(
            Domain("id", "in", [self.ai_user.id, self.user.id])
            & Domain("im_status", "!=", "online")
        )
        self.assertSetEqual(set(users_not_online.ids), {self.user.id})

    def test_chat(self):
        """Answer is direct in this case"""
        self.assertFalse(
            self.env["mail.message"].search(
                Domain("res_id", "=", self.chat.id)
                & Domain("model", "=", "discuss.channel")
            ),
        )
        with mock.patch("requests.post") as mock_post:
            mock_post.return_value = mock.Mock(
                status_code=200, json=lambda: {"body": "My message"}
            )
            self.chat.with_user(self.user.id).message_post(
                body="Test message",
            )
            mock_post.assert_called_once()
        self.assertEqual(
            2,
            self.env["mail.message"].search_count(
                Domain("res_id", "=", self.chat.id)
                & Domain("model", "=", "discuss.channel")
            ),
        )

    def test_channel_not_called(self):
        """No AI bridge should be called when the user is not callend in the channel"""
        self.assertFalse(
            self.env["mail.message"].search(
                Domain("res_id", "=", self.channel.id)
                & Domain("model", "=", "discuss.channel")
            ),
        )
        with mock.patch("requests.post") as mock_post:
            mock_post.return_value = mock.Mock(
                status_code=200, json=lambda: {"body": "My message"}
            )
            self.channel.with_user(self.user.id).message_post(
                body="Test message",
            )
            mock_post.assert_not_called()
        self.assertEqual(
            1,
            self.env["mail.message"].search_count(
                Domain("res_id", "=", self.channel.id)
                & Domain("model", "=", "discuss.channel")
            ),
        )

    def test_channel_called(self):
        """Test that AI answers only if they are called in channels"""
        self.assertFalse(
            self.env["mail.message"].search(
                Domain("res_id", "=", self.channel.id)
                & Domain("model", "=", "discuss.channel")
            ),
        )
        with mock.patch("requests.post") as mock_post:
            mock_post.return_value = mock.Mock(
                status_code=200, json=lambda: {"body": "My message"}
            )
            self.channel.with_user(self.user.id).message_post(
                body="Test message",
                partner_ids=[self.ai_user.partner_id.id],
            )
            mock_post.assert_called_once()
        self.assertEqual(
            2,
            self.env["mail.message"].search_count(
                Domain("res_id", "=", self.channel.id)
                & Domain("model", "=", "discuss.channel")
            ),
        )

    def test_channel_multiple_calls(self):
        """Test that AI answers might be from multiple users
        in the channel at the same time"""
        self.assertFalse(
            self.env["mail.message"].search(
                Domain("res_id", "=", self.channel.id)
                & Domain("model", "=", "discuss.channel")
            ),
        )
        self.user.ai_bridge_id = self.bridge
        with mock.patch("requests.post") as mock_post:
            mock_post.return_value = mock.Mock(
                status_code=200, json=lambda: {"body": "My message"}
            )
            self.channel.message_post(
                body="Test message",
                partner_ids=[self.ai_user.partner_id.id, self.user.partner_id.id],
            )
            mock_post.assert_called()
        self.assertEqual(
            3,
            self.env["mail.message"].search_count(
                Domain("res_id", "=", self.channel.id)
                & Domain("model", "=", "discuss.channel")
            ),
        )

    def test_chat_ai_no_answer(self):
        """Test that AI does not answer to AI messages"""
        self.assertFalse(
            self.env["mail.message"].search(
                Domain("res_id", "=", self.channel.id)
                & Domain("model", "=", "discuss.channel")
            ),
        )
        self.user.ai_bridge_id = self.bridge
        with mock.patch("requests.post") as mock_post:
            mock_post.return_value = mock.Mock(
                status_code=200, json=lambda: {"body": "My message"}
            )
            self.channel.with_user(self.user.id).message_post(
                body="Test message",
                partner_ids=[self.ai_user.partner_id.id],
            )
            mock_post.assert_not_called()
        self.assertEqual(
            1,
            self.env["mail.message"].search_count(
                Domain("res_id", "=", self.channel.id)
                & Domain("model", "=", "discuss.channel")
            ),
        )
