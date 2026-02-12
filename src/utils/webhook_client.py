"""
Webhook Client - Send results to external APIs

Supports async callbacks for query results.
"""
import aiohttp
import asyncio
from typing import Dict, Any, Optional
from src.utils.logger import get_logger

logger = get_logger(__name__)


class WebhookClient:
    """Handle webhook callbacks to external services"""

    def __init__(self, timeout: int = 30):
        """
        Initialize webhook client.

        Args:
            timeout: Request timeout in seconds
        """
        self.timeout = aiohttp.ClientTimeout(total=timeout)

    async def send_result(
        self,
        webhook_url: str,
        data: Dict[str, Any],
        headers: Optional[Dict[str, str]] = None,
        retry_count: int = 3
    ) -> bool:
        """
        Send query result to webhook URL.

        Args:
            webhook_url: Target URL for callback
            data: Payload to send (dict will be converted to JSON)
            headers: Optional custom headers
            retry_count: Number of retry attempts on failure

        Returns:
            True if successful, False otherwise
        """
        if not webhook_url:
            logger.warning("webhook_url_empty")
            return False

        # Default headers
        default_headers = {
            "Content-Type": "application/json",
            "User-Agent": "HouseAgent-Webhook/2.0"
        }

        if headers:
            default_headers.update(headers)

        logger.info("sending_webhook", url=webhook_url[:50], payload_keys=list(data.keys()))

        for attempt in range(retry_count):
            try:
                async with aiohttp.ClientSession(timeout=self.timeout) as session:
                    async with session.post(
                        webhook_url,
                        json=data,
                        headers=default_headers
                    ) as response:
                        response_text = await response.text()

                        if response.status in [200, 201, 202, 204]:
                            logger.info(
                                "webhook_success",
                                url=webhook_url[:50],
                                status=response.status,
                                attempt=attempt + 1
                            )
                            return True
                        else:
                            logger.warning(
                                "webhook_non_200",
                                url=webhook_url[:50],
                                status=response.status,
                                response=response_text[:200],
                                attempt=attempt + 1
                            )

            except aiohttp.ClientError as e:
                logger.error(
                    "webhook_client_error",
                    url=webhook_url[:50],
                    error=str(e),
                    attempt=attempt + 1
                )

            except asyncio.TimeoutError:
                logger.error(
                    "webhook_timeout",
                    url=webhook_url[:50],
                    attempt=attempt + 1
                )

            except Exception as e:
                logger.error(
                    "webhook_unexpected_error",
                    url=webhook_url[:50],
                    error=str(e),
                    attempt=attempt + 1
                )

            # Wait before retry (exponential backoff)
            if attempt < retry_count - 1:
                wait_time = 2 ** attempt
                logger.info("webhook_retry_wait", seconds=wait_time)
                await asyncio.sleep(wait_time)

        logger.error("webhook_failed_all_retries", url=webhook_url[:50])
        return False

    async def send_batch(
        self,
        webhooks: Dict[str, str],
        data: Dict[str, Any]
    ) -> Dict[str, bool]:
        """
        Send same data to multiple webhooks concurrently.

        Args:
            webhooks: Dict of {webhook_name: webhook_url}
            data: Payload to send to all webhooks

        Returns:
            Dict of {webhook_name: success_bool}
        """
        logger.info("sending_batch_webhooks", count=len(webhooks))

        tasks = []
        webhook_names = []

        for name, url in webhooks.items():
            tasks.append(self.send_result(url, data))
            webhook_names.append(name)

        results = await asyncio.gather(*tasks, return_exceptions=True)

        # Map results back to webhook names
        status = {}
        for name, result in zip(webhook_names, results):
            if isinstance(result, bool):
                status[name] = result
            else:
                logger.error("webhook_batch_exception", name=name, error=str(result))
                status[name] = False

        success_count = sum(1 for v in status.values() if v)
        logger.info(
            "batch_webhooks_complete",
            total=len(webhooks),
            success=success_count,
            failed=len(webhooks) - success_count
        )

        return status


# Global instance
webhook_client = WebhookClient()
