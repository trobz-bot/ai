# Copyright 2025 Dixmit
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models
from odoo.osv.expression import Domain


class ResUsers(models.Model):
    _inherit = "res.users"

    ai_bridge_id = fields.Many2one(
        "ai.bridge", string="AI Bridge", domain=[("usage", "=", "chatter")]
    )

    def _compute_im_status(self):
        """
        Override to set im_status to 'online' for users
        that have an associated user with an AI bridge.
        Useful for Live chat
        """
        for record in self.filtered(lambda r: r.ai_bridge_id):
            record.im_status = "online"
        to_process = self.filtered(lambda r: not r.ai_bridge_id)
        if not to_process:
            return
        return super(ResUsers, to_process)._compute_im_status()

    def _search_im_status(self, operator, value):
        """
        Keep search results aligned with the compute logic that forces users
        with an AI bridge to stay online.
        """
        base_domain = super()._search_im_status(operator, value)
        if not isinstance(base_domain, Domain):
            base_domain = Domain(base_domain)

        matches_online = self._im_status_online_matches(operator, value)
        if matches_online is None:
            return base_domain

        ai_domain = Domain([("ai_bridge_id", "!=", False)])
        non_ai_domain = Domain([("ai_bridge_id", "=", False)])
        base_non_ai = base_domain & non_ai_domain

        return base_non_ai | ai_domain if matches_online else base_non_ai

    @staticmethod
    def _im_status_online_matches(operator, value):
        if operator == "=":
            return value == "online"
        if operator == "!=":
            return value != "online"
        if operator == "in":
            return "online" in value if isinstance(value, (list, tuple, set)) else None
        if operator == "not in":
            return (
                "online" not in value if isinstance(value, (list, tuple, set)) else None
            )
        return None
