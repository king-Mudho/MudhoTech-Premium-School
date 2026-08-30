"""
Sending happens here, not in the request.

★ BR-MSG-007. Legacy looped over every recipient inside the HTTP request,
calling `send_mail()` and `sendSMS()` one at a time. A blast to the whole school
was thousands of synchronous network calls in one page load; it would time out
long before it finished, and the half that had gone out was unrecorded because
`send_group()` stored an empty recipient list.
"""

import logging

from celery import shared_task

logger = logging.getLogger(__name__)


@shared_task(name="messaging.run_campaign", bind=True, max_retries=0)
def run_campaign(self, campaign_id):
    """
    Deliver one queued campaign.

    No automatic retry: a retry would re-read the pending rows and could
    double-send to anybody already delivered. Failures are recorded per
    recipient and re-sent deliberately, from the failure list.
    """
    from apps.messaging.services import campaign_service

    result = campaign_service.deliver(campaign_id)
    logger.info("Campaign %s: %s", campaign_id, result)
    return result
