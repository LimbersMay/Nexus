import logging
from abc import ABC, abstractmethod

from plyer import notification

logger = logging.getLogger("nexus.notifications")


class NotificationService(ABC):
    @abstractmethod
    def send_notification(self, message: str):
        pass


class SilentNotificationService(NotificationService):
    def send_notification(self, message: str):
        pass


class PlyerNotificationService(NotificationService):
    def send_notification(self, message: str):
        # A notification that cannot be shown must not stop the work
        try:
            notification.notify(
                title="Assistant",
                message=message,
                app_icon="assets/work.ico",
                timeout=8
            )
        except Exception as e:
            logger.error("Error showing the notification \"%s\": %s", message, e)
