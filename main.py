import datetime
import logging

from models.app_config import ZoneConfig, RootConfig
from file_sorter import FileSorter
from helpers.config_loader import load_config
from helpers.directory_creator import DirectoryCreator
from helpers.logging_setup import setup_logging
from models.models import ScheduleConfig
from registry_checker import Auditor
from services.json_config_persister import JsonConfigPersister
from services.notification_service import NotificationService, PlyerNotificationService
from services.ordered_files_repository import ConfigOrderedFilesRepository
from services.path_repository import ConfigPathRepository
from services.settings_repository import ConfigSettingsRepository

LOG_PATH = "data/nexus.log"

logger = logging.getLogger("nexus.main")


def is_zone_allowed_to_run(schedule: ScheduleConfig) -> bool:
    """"
    Evaluate if the current rule can be applied according to its schedule configuration.
     - If the rule has no schedule, it's always allowed.
     - If the rule has a schedule, check if it's enabled and if the current time falls within the allowed days and hours.
    """

    if not schedule or not schedule.enabled:
        return True

    now_dt = datetime.datetime.now()
    current_time = now_dt.time()
    current_day_name = now_dt.strftime("%A")

    allowed_days = schedule.allowed_days
    start_time = schedule.start_time
    end_time = schedule.end_time

    # Compare the weekkday
    if allowed_days and current_day_name not in allowed_days:
        return False

    # Compare window time
    if start_time and end_time:
        if start_time <= end_time:
            if not (start_time <= current_time <= end_time):
                return False
        else:  # Time window spans midnight
            if not (current_time >= start_time or current_time <= end_time):
                return False

    return True


def process_zone(zone_config: ZoneConfig, persister: JsonConfigPersister, notification_service: NotificationService):
    path_repository = ConfigPathRepository(zone_config.paths)
    settings_repository = ConfigSettingsRepository(zone_config)
    ordered_files_repository = ConfigOrderedFilesRepository(zone_config, persister)

    # 1. Create the directories if they do not exist
    directory_creator = DirectoryCreator(path_repository, settings_repository)
    directory_creator.execute()

    # 2. Check the files
    auditor = Auditor(path_repository, ordered_files_repository, settings_repository, notification_service, zone_config)
    auditor.check_files()

    # 3. Sort the files
    file_organizer = FileSorter(path_repository, settings_repository, ordered_files_repository,
                                notification_service, zone_config)
    file_organizer.sort()


def main():
    json_path = "data/settings.json"

    errors = setup_logging(LOG_PATH)
    notification_service = PlyerNotificationService()

    try:
        root_config: RootConfig = load_config(json_path)
    except Exception as e:
        logger.error("Error loading configuration: %s", e)
        notification_service.send_notification(f"The configuration could not be loaded. See {LOG_PATH}")
        return

    global_persister = JsonConfigPersister(json_path, root_config)

    for zone_config in root_config.zones:
        if not is_zone_allowed_to_run(zone_config.schedule):
            continue

        # A zone that fails must not stop the others
        try:
            process_zone(zone_config, global_persister, notification_service)
        except Exception:
            logger.exception("Error processing the %s zone", zone_config.zone_name)

    if errors.count > 0:
        notification_service.send_notification(f"Finished with {errors.count} error(s). See {LOG_PATH}")


if __name__ == "__main__":
    main()
