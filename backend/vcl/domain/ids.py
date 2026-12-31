"""Typed identifiers so a user id cannot be passed where a key id is required."""

from typing import NewType
from uuid import UUID

UserId = NewType("UserId", UUID)
ProjectId = NewType("ProjectId", UUID)
ApiKeyId = NewType("ApiKeyId", UUID)
AuditEventId = NewType("AuditEventId", UUID)
RawRequirementId = NewType("RawRequirementId", UUID)
PrdItemId = NewType("PrdItemId", UUID)
UiSpecId = NewType("UiSpecId", UUID)
UiSpecImageId = NewType("UiSpecImageId", UUID)
SystemDesignId = NewType("SystemDesignId", UUID)
DevTaskId = NewType("DevTaskId", UUID)
TestCaseId = NewType("TestCaseId", UUID)
TestRunId = NewType("TestRunId", UUID)
TestFeedbackId = NewType("TestFeedbackId", UUID)
EvidenceId = NewType("EvidenceId", UUID)
ImpactFlagId = NewType("ImpactFlagId", UUID)
BuildId = NewType("BuildId", UUID)
RevisionId = NewType("RevisionId", UUID)
TraceLinkId = NewType("TraceLinkId", UUID)
