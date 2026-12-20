"""Repairs flow for System Log Monitor."""
from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.components.repairs import RepairsFlow, RepairsFlowResult
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
)
from homeassistant.loader import IntegrationNotFound, async_get_integration

from .const import CONF_IGNORED_ISSUES, DOMAIN


async def _async_get_issue_tracker_url(hass: HomeAssistant, source: str) -> str:
    """Resolve the issue tracker URL for a log source path or logger name."""
    normalized = source.replace("/", ".")
    domain = None

    if "custom_components." in normalized:
        parts = normalized.split("custom_components.")[1].split(".")
        domain = parts[0] if parts else None
    elif "homeassistant.components." in normalized:
        parts = normalized.split("homeassistant.components.")[1].split(".")
        domain = parts[0] if parts else None
    elif normalized and normalized != "unknown":
        domain = normalized.split(".")[0]

    if domain:
        try:
            integration = await async_get_integration(hass, domain)
            if integration.issue_tracker:
                return integration.issue_tracker
            if not integration.is_built_in and integration.documentation:
                return integration.documentation
            if integration.is_built_in:
                return "https://github.com/home-assistant/core/issues/new"
        except IntegrationNotFound:
            pass

    return "https://github.com/issues/new"


class SystemLogRepairFlow(RepairsFlow):
    """Handler for system log issue fixing flow."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> RepairsFlowResult:
        """First page: Show details, log reference link, and 3 specific repair action choices."""
        issue_entry = ir.async_get(self.hass).issues.get((DOMAIN, self.issue_id))
        data = issue_entry.data if issue_entry and issue_entry.data else {}

        message = data.get("message", "No log details available.")
        domain = data.get("domain", "unknown")

        logs_url = "/config/logs"

        if user_input is not None:
            action = user_input.get("action_choice")

            if action == "github":
                return await self.async_step_github()

            if action == "fixed":
                ir.async_delete_issue(self.hass, DOMAIN, self.issue_id)
                return self.async_create_entry(title="", data={})

            if action == "ignore":
                fingerprint = data.get("fingerprint", "")
                entries = self.hass.config_entries.async_entries(DOMAIN)
                for entry in entries:
                    current_options = dict(entry.options)
                    if not current_options:
                        current_options = dict(entry.data)

                    ignored = list(current_options.get(CONF_IGNORED_ISSUES, []))
                    if fingerprint and fingerprint not in ignored:
                        ignored.append(fingerprint)
                        current_options[CONF_IGNORED_ISSUES] = ignored
                        self.hass.config_entries.async_update_entry(
                            entry, options=current_options
                        )

                ir.async_delete_issue(self.hass, DOMAIN, self.issue_id)
                return self.async_create_entry(title="", data={})

        schema = vol.Schema(
            {
                vol.Required("action_choice"): SelectSelector(
                    SelectSelectorConfig(
                        options=[
                            SelectOptionDict(
                                value="github", label="Report as github issue"
                            ),
                            SelectOptionDict(
                                value="fixed",
                                label="I've fixed this, tell me if it happens again",
                            ),
                            SelectOptionDict(
                                value="ignore", label="Ignore this log message"
                            ),
                        ]
                    )
                )
            }
        )

        return self.async_show_form(
            step_id="init",
            data_schema=schema,
            description_placeholders={
                "domain": domain,
                "message": message,
                "logs_url": logs_url,
            },
        )

    async def async_step_github(
        self, user_input: dict[str, Any] | None = None
    ) -> RepairsFlowResult:
        """Secondary step with the responsible repository's GitHub issue link."""
        if user_input is not None:
            ir.async_delete_issue(self.hass, DOMAIN, self.issue_id)
            return self.async_create_entry(title="", data={})

        issue_entry = ir.async_get(self.hass).issues.get((DOMAIN, self.issue_id))
        data = issue_entry.data if issue_entry and issue_entry.data else {}
        domain = data.get("domain", "unknown")

        github_url = await _async_get_issue_tracker_url(self.hass, domain)

        return self.async_show_form(
            step_id="github",
            data_schema=vol.Schema({}),
            description_placeholders={
                "message": data.get("message", "No log details available."),
                "github_url": github_url,
            },
        )


class SystemLogRedirectRepairFlow(RepairsFlow):
    """Fallback flow if required."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> RepairsFlowResult:
        return self.async_create_entry(title="", data={})


async def async_create_fix_flow(
    hass: HomeAssistant,
    issue_id: str,
    data: dict[str, Any] | None,
) -> RepairsFlow:
    """Create flow for handling repairs."""
    return SystemLogRepairFlow()