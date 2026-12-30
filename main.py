import datetime

from models.app_config import ZoneConfig, RootConfig
from file_sorter import FileSorter
from helpers.config_loader import load_config
from helpers.directory_creator import DirectoryCreator
from models.models import ScheduleConfig
from registry_checker import Auditor
from services.json_config_persister import JsonConfigPersister
from services.notification_service import PlyerNotificationService
from services.ordered_files_repository import ConfigOrderedFilesRepository
from services.path_repository import ConfigPathRepository
from services.settings_repository import ConfigSettingsRepository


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


def main():
    json_path = "data/settings.json"

    try:
        root_config: RootConfig = load_config(json_path)
    except Exception as e:
        print(f"Error loading configuration: {e}")
        return

    global_persister = JsonConfigPersister(json_path, root_config)
    notification_service = PlyerNotificationService()

    for zone_config in root_config.zones:
        if zone_config.schedule:
            if not is_zone_allowed_to_run(zone_config.schedule):
                continue

        path_repository = ConfigPathRepository(zone_config.paths)
        settings_repository = ConfigSettingsRepository(zone_config)
        ordered_files_repository = ConfigOrderedFilesRepository(zone_config, global_persister)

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


if __name__ == "__main__":
    main()
