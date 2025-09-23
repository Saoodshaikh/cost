from celery import shared_task
from aiops.tasks import run_rules_for_alert
from integ.schedule.utils import format_schedule_date
from uldb.bulk_strings import SEND_BEFORE_OR_AFTER_MAINTENANCE_WINDOW_NOTIFICATION
from .models import MaintenanceSchedules
from django.conf import settings
from django.core.mail import EmailMessage
from django.utils import timezone
from uldb.celery_dynamic_conditions import task_config

import logging

APP_QUEUE = ['veryfast']
APP_AUTOSCALE = {
    'veryfast': '16,1',
}

logger = logging.getLogger(__name__)


def send_maintenance_notification(message, email_list):
    try:
        subject = "Maintenance Schedule Notification"
        logger.info("Sending maintenance notification to: %s", email_list)
        email = EmailMessage(
            subject,
            message,
            settings.DEFAULT_FROM_EMAIL,
            email_list,
        )
        email.send()
        logger.info("Successfully sent maintenance notification to: %s", email_list)
    except Exception as e:
        logger.error("Error sending maintenance notification: %s", str(e))


@task_config(speed='veryfast')
@shared_task(bind=True)
def maintenance_schedule_task(self):
    logger.info("Starting maintenance schedule task")
    try:
        for ms in MaintenanceSchedules.objects.filter(maintenance_status=True, send_notification=True, is_delete=False):
            logger.debug("Processing maintenance schedule: %s", ms.name)
            current_datetime = timezone.now()
            current_datetime_in_timezone = current_datetime.astimezone(timezone.pytz.timezone(ms.timezone))
            try:
                if ms.schedule_type == 'One-time':
                    logger.debug("Schedule type is One-time for: %s", ms.name)
                    if (
                        ms.send_before_window
                        and current_datetime_in_timezone.day == ms.start_date.day
                        and current_datetime_in_timezone.month == ms.start_date.month
                        and current_datetime_in_timezone.year == ms.start_date.year
                        and current_datetime_in_timezone.hour == ms.schedule_start_time_hr
                        and current_datetime_in_timezone.minute == ms.schedule_start_time_min
                    ):
                        message = SEND_BEFORE_OR_AFTER_MAINTENANCE_WINDOW_NOTIFICATION.format(
                            name=ms.name,
                            description=ms.description,
                            start_date=format_schedule_date(ms.start_date, ms.schedule_start_time_hr, ms.schedule_start_time_min),
                            end_date=format_schedule_date(ms.end_date, ms.schedule_end_time_hr, ms.schedule_end_time_min)
                        )
                        send_maintenance_notification(message, ms.notification_email)
                    elif (
                        ms.send_after_window
                        and current_datetime_in_timezone.day == ms.end_date.day
                        and current_datetime_in_timezone.month == ms.end_date.month
                        and current_datetime_in_timezone.year == ms.end_date.year
                        and current_datetime_in_timezone.hour == ms.schedule_end_time_hr
                        and current_datetime_in_timezone.minute == ms.schedule_end_time_min
                    ):
                        message = SEND_BEFORE_OR_AFTER_MAINTENANCE_WINDOW_NOTIFICATION.format(
                            name=ms.name,
                            description=ms.description,
                            start_date=format_schedule_date(ms.start_date, ms.schedule_start_time_hr, ms.schedule_start_time_min),
                            end_date=format_schedule_date(ms.end_date, ms.schedule_end_time_hr, ms.schedule_end_time_min)
                        )
                        send_maintenance_notification(message, ms.notification_email)
                elif ms.schedule_type == 'Recurring':
                    logger.debug("Schedule type is Recurring for: %s", ms.name)
                    if ms.recurrence_pattern == 'Daily':
                        if ms.daily_type == 'Every Weekday':
                            if ms.daily_type == 'Every Weekday':
                                if (
                                    ms.send_before_window
                                    and current_datetime_in_timezone.day >= ms.start_date.day
                                    and current_datetime_in_timezone.month >= ms.start_date.month
                                    and current_datetime_in_timezone.year >= ms.start_date.year
                                    and current_datetime_in_timezone.hour == ms.schedule_start_time_hr
                                    and current_datetime_in_timezone.minute == ms.schedule_start_time_min
                                ):
                                    if (
                                        ms.end_date is None
                                        or (
                                            current_datetime_in_timezone.day <= ms.end_date.day
                                            and current_datetime_in_timezone.month <= ms.end_date.month
                                            and current_datetime_in_timezone.year <= ms.end_date.year
                                            and current_datetime_in_timezone.hour <= ms.schedule_end_time_hr
                                            and current_datetime_in_timezone.minute <= ms.schedule_end_time_min
                                        )
                                    ):
                                        if current_datetime_in_timezone.weekday() not in [5, 6]:
                                            if ms.ends_never:
                                                end_date = "No End Date"
                                            else:
                                                end_date = ms.end_date
                                            message = SEND_BEFORE_OR_AFTER_MAINTENANCE_WINDOW_NOTIFICATION.format(
                                                name=ms.name,
                                                description=ms.description,
                                                start_date=format_schedule_date(ms.start_date, ms.schedule_start_time_hr, ms.schedule_start_time_min),
                                                end_date=format_schedule_date(end_date, ms.schedule_end_time_hr, ms.schedule_end_time_min)
                                            )
                                            send_maintenance_notification(message, ms.notification_email)
                        elif (
                            ms.send_after_window
                            and current_datetime_in_timezone.hour == ms.schedule_end_time_hr
                            and current_datetime_in_timezone.minute == ms.schedule_end_time_min
                            and current_datetime_in_timezone.weekday() not in [5, 6]
                        ):
                            if (
                                ms.end_date is None
                                or (
                                    current_datetime_in_timezone.day <= ms.end_date.day
                                    and current_datetime_in_timezone.month <= ms.end_date.month
                                    and current_datetime_in_timezone.year <= ms.end_date.year
                                )
                            ):
                                if ms.ends_never:
                                    end_date = "No End Date"
                                else:
                                    end_date = ms.end_date
                                message = SEND_BEFORE_OR_AFTER_MAINTENANCE_WINDOW_NOTIFICATION.format(
                                    name=ms.name,
                                    description=ms.description,
                                    start_date=format_schedule_date(ms.start_date, ms.schedule_start_time_hr, ms.schedule_start_time_min),
                                    end_date=format_schedule_date(end_date, ms.schedule_end_time_hr, ms.schedule_end_time_min)
                                )
                                send_maintenance_notification(message, ms.notification_email)
                    elif ms.daily_type == 'Every Custom Day':
                        if (
                            ms.send_before_window
                            and current_datetime_in_timezone.day >= ms.start_date.day
                            and current_datetime_in_timezone.month >= ms.start_date.month
                            and current_datetime_in_timezone.year >= ms.start_date.year
                            and current_datetime_in_timezone.hour == ms.schedule_start_time_hr
                            and current_datetime_in_timezone.minute == ms.schedule_start_time_min
                        ):
                            if (
                                ms.end_date is None
                                or (
                                    current_datetime_in_timezone.day <= ms.end_date.day
                                    and current_datetime_in_timezone.month <= ms.end_date.month
                                    and current_datetime_in_timezone.year <= ms.end_date.year
                                    and current_datetime_in_timezone.hour <= ms.schedule_end_time_hr
                                    and current_datetime_in_timezone.minute <= ms.schedule_end_time_min
                                )
                            ):
                                days_difference = current_datetime_in_timezone.day - ms.start_date.day
                                if days_difference % ms.every_day_count == 0:
                                    if ms.ends_never:
                                        end_date = "No End Date"
                                    else:
                                        end_date = ms.end_date
                                    message = SEND_BEFORE_OR_AFTER_MAINTENANCE_WINDOW_NOTIFICATION.format(
                                        name=ms.name,
                                        description=ms.description,
                                        start_date=format_schedule_date(ms.start_date, ms.schedule_start_time_hr, ms.schedule_start_time_min),
                                        end_date=format_schedule_date(end_date, ms.schedule_end_time_hr, ms.schedule_end_time_min)
                                    )
                                    send_maintenance_notification(message, ms.notification_email)
                        elif (
                            ms.send_after_window
                            and current_datetime_in_timezone.hour == ms.schedule_end_time_hr
                            and current_datetime_in_timezone.minute == ms.schedule_end_time_min
                        ):
                            if (
                                ms.end_date is None
                                or (
                                    current_datetime_in_timezone.day <= ms.end_date.day
                                    and current_datetime_in_timezone.month <= ms.end_date.month
                                    and current_datetime_in_timezone.year <= ms.end_date.year
                                )
                            ):
                                days_difference = current_datetime_in_timezone.day - ms.start_date.day
                                if days_difference % ms.every_day_count == 0:
                                    if ms.ends_never:
                                        end_date = "No End Date"
                                    else:
                                        end_date = ms.end_date
                                    message = SEND_BEFORE_OR_AFTER_MAINTENANCE_WINDOW_NOTIFICATION.format(
                                        name=ms.name,
                                        description=ms.description,
                                        start_date=format_schedule_date(ms.start_date, ms.schedule_start_time_hr, ms.schedule_start_time_min),
                                        end_date=format_schedule_date(end_date, ms.schedule_end_time_hr, ms.schedule_end_time_min)
                                    )
                                send_maintenance_notification(message, ms.notification_email)
                elif ms.recurrence_pattern == 'Weekly':
                    if (
                        ms.send_before_window
                        and current_datetime_in_timezone.day >= ms.start_date.day
                        and current_datetime_in_timezone.month >= ms.start_date.month
                        and current_datetime_in_timezone.year >= ms.start_date.year
                        and current_datetime_in_timezone.hour == ms.schedule_start_time_hr
                        and current_datetime_in_timezone.minute == ms.schedule_start_time_min
                    ):
                        if (
                            ms.end_date is None
                            or (
                                current_datetime_in_timezone.day <= ms.end_date.day
                                and current_datetime_in_timezone.month <= ms.end_date.month
                                and current_datetime_in_timezone.year <= ms.end_date.year
                                and current_datetime_in_timezone.hour <= ms.schedule_end_time_hr
                                and current_datetime_in_timezone.minute <= ms.schedule_end_time_min
                            )
                        ):
                            current_weekday = current_datetime_in_timezone.strftime('%a')
                            if current_weekday in ms.weekday:
                                if ms.ends_never:
                                    end_date = "No End Date"
                                else:
                                    end_date = ms.end_date
                                message = SEND_BEFORE_OR_AFTER_MAINTENANCE_WINDOW_NOTIFICATION.format(
                                    name=ms.name,
                                    description=ms.description,
                                    start_date=format_schedule_date(ms.start_date, ms.schedule_start_time_hr, ms.schedule_start_time_min),
                                    end_date=format_schedule_date(end_date, ms.schedule_end_time_hr, ms.schedule_end_time_min)
                                )
                                send_maintenance_notification(message, ms.notification_email)
                    elif (
                        ms.send_after_window
                        and current_datetime_in_timezone.hour == ms.schedule_end_time_hr
                        and current_datetime_in_timezone.minute == ms.schedule_end_time_min
                    ):
                        if (
                            ms.end_date is None
                            or (
                                current_datetime_in_timezone.day <= ms.end_date.day
                                and current_datetime_in_timezone.month <= ms.end_date.month
                                and current_datetime_in_timezone.year <= ms.end_date.year
                            )
                        ):
                            current_weekday = current_datetime_in_timezone.strftime('%a')
                            if current_weekday in ms.weekday:
                                if ms.ends_never:
                                    end_date = "No End Date"
                                else:
                                    end_date = ms.end_date
                                message = SEND_BEFORE_OR_AFTER_MAINTENANCE_WINDOW_NOTIFICATION.format(
                                    name=ms.name,
                                    description=ms.description,
                                    start_date=format_schedule_date(ms.start_date, ms.schedule_start_time_hr, ms.schedule_start_time_min),
                                    end_date=format_schedule_date(end_date, ms.schedule_end_time_hr, ms.schedule_end_time_min)
                                )
                                send_maintenance_notification(message, ms.notification_email)
                elif ms.recurrence_pattern == 'Monthly':
                    if ms.monthly_type == 'Every Month':
                        if (
                            ms.send_before_window
                            and current_datetime_in_timezone.day >= ms.start_date.day
                            and current_datetime_in_timezone.month >= ms.start_date.month
                            and current_datetime_in_timezone.year >= ms.start_date.year
                            and current_datetime_in_timezone.hour == ms.schedule_start_time_hr
                            and current_datetime_in_timezone.minute == ms.schedule_start_time_min
                        ):
                            if (
                                ms.end_date is None
                                or (
                                    current_datetime_in_timezone.day <= ms.end_date.day
                                    and current_datetime_in_timezone.month <= ms.end_date.month
                                    and current_datetime_in_timezone.year <= ms.end_date.year
                                    and current_datetime_in_timezone.hour <= ms.schedule_end_time_hr
                                    and current_datetime_in_timezone.minute <= ms.schedule_end_time_min
                                )
                            ):
                                if current_datetime_in_timezone.day == ms.every_month_count:
                                    if ms.ends_never:
                                        end_date = "No End Date"
                                    else:
                                        end_date = ms.end_date
                                    message = SEND_BEFORE_OR_AFTER_MAINTENANCE_WINDOW_NOTIFICATION.format(
                                        name=ms.name,
                                        description=ms.description,
                                        start_date=format_schedule_date(ms.start_date, ms.schedule_start_time_hr, ms.schedule_start_time_min),
                                        end_date=format_schedule_date(end_date, ms.schedule_end_time_hr, ms.schedule_end_time_min)
                                    )
                                    send_maintenance_notification(message, ms.notification_email)
                        elif (
                            ms.send_after_window
                            and current_datetime_in_timezone.hour == ms.schedule_end_time_hr
                            and current_datetime_in_timezone.minute == ms.schedule_end_time_min
                        ):
                            if (
                                ms.end_date is None
                                or (
                                    current_datetime_in_timezone.day <= ms.end_date.day
                                    and current_datetime_in_timezone.month <= ms.end_date.month
                                    and current_datetime_in_timezone.year <= ms.end_date.year
                                )
                            ):
                                if current_datetime_in_timezone.day == ms.every_month_count:
                                    if ms.ends_never:
                                        end_date = "No End Date"
                                    else:
                                        end_date = ms.end_date
                                    message = SEND_BEFORE_OR_AFTER_MAINTENANCE_WINDOW_NOTIFICATION.format(
                                        name=ms.name,
                                        description=ms.description,
                                        start_date=format_schedule_date(ms.start_date, ms.schedule_start_time_hr, ms.schedule_start_time_min),
                                        end_date=format_schedule_date(end_date, ms.schedule_end_time_hr, ms.schedule_end_time_min)
                                    )
                                    send_maintenance_notification(message, ms.notification_email)
                    elif ms.monthly_type == 'Every Custom Month Day':
                        if (
                            ms.send_before_window
                            and current_datetime_in_timezone.day >= ms.start_date.day
                            and current_datetime_in_timezone.month >= ms.start_date.month
                            and current_datetime_in_timezone.year >= ms.start_date.year
                            and current_datetime_in_timezone.hour == ms.schedule_start_time_hr
                            and current_datetime_in_timezone.minute == ms.schedule_start_time_min
                        ):
                            if (
                                ms.end_date is None
                                or (
                                    current_datetime_in_timezone.day <= ms.end_date.day
                                    and current_datetime_in_timezone.month <= ms.end_date.month
                                    and current_datetime_in_timezone.year <= ms.end_date.year
                                    and current_datetime_in_timezone.hour <= ms.schedule_end_time_hr
                                    and current_datetime_in_timezone.minute <= ms.schedule_end_time_min
                                )
                            ):
                                week_days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
                                occurence_of_month = ["First", "Second", "Third", "Fourth", "Fifth"]
                                day_of_week = current_datetime_in_timezone.weekday()
                                occurence = (current_datetime_in_timezone.day - 1) // 7 + 1
                                if (
                                    week_days[day_of_week] == ms.every_custom_month_weekday
                                    and occurence_of_month[occurence - 1] == ms.every_custom_month_day
                                ):
                                    if ms.ends_never:
                                        end_date = "No End Date"
                                    else:
                                        end_date = ms.end_date
                                    message = SEND_BEFORE_OR_AFTER_MAINTENANCE_WINDOW_NOTIFICATION.format(
                                        name=ms.name,
                                        description=ms.description,
                                        start_date=format_schedule_date(ms.start_date, ms.schedule_start_time_hr, ms.schedule_start_time_min),
                                        end_date=format_schedule_date(end_date, ms.schedule_end_time_hr, ms.schedule_end_time_min)
                                    )
                                    send_maintenance_notification(message, ms.notification_email)
                        elif (
                            ms.send_after_window
                            and current_datetime_in_timezone.hour == ms.schedule_end_time_hr
                            and current_datetime_in_timezone.minute == ms.schedule_end_time_min
                        ):
                            if (
                                ms.end_date is None
                                or (
                                    current_datetime_in_timezone.day <= ms.end_date.day
                                    and current_datetime_in_timezone.month <= ms.end_date.month
                                    and current_datetime_in_timezone.year <= ms.end_date.year
                                )
                            ):
                                week_days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
                                occurence_of_month = ["First", "Second", "Third", "Fourth", "Fifth"]
                                day_of_week = current_datetime_in_timezone.weekday()
                                occurence = (current_datetime_in_timezone.day - 1) // 7 + 1
                                if (
                                    week_days[day_of_week] == ms.every_custom_month_weekday
                                    and occurence_of_month[occurence - 1] == ms.every_custom_month_day
                                ):
                                    if ms.ends_never:
                                        end_date = "No End Date"
                                    else:
                                        end_date = ms.end_date
                                    message = SEND_BEFORE_OR_AFTER_MAINTENANCE_WINDOW_NOTIFICATION.format(
                                        name=ms.name,
                                        description=ms.description,
                                        start_date=format_schedule_date(ms.start_date, ms.schedule_start_time_hr, ms.schedule_start_time_min),
                                        end_date=format_schedule_date(end_date, ms.schedule_end_time_hr, ms.schedule_end_time_min)
                                    )
                                    send_maintenance_notification(message, ms.notification_email)
            except Exception as e:
                logger.error("Error processing schedule %s: %s", ms.name, str(e))
                continue
        logger.info("Completed maintenance schedule task")
    except Exception as e:
        logger.error("Error in maintenance_schedule_task: %s", str(e))


@task_config(speed='veryfast')
@shared_task(bind=True)
def maintenance_schedule_correlate_task(self):
    logger.info("Executing Maintenance Scheduler")
    try:
        for ms in MaintenanceSchedules.objects.filter(
            maintenance_status=True,
            is_delete=False,
            has_alerts=True
        ):
            current_datetime = timezone.now()
            current_datetime_in_timezone = current_datetime.astimezone(timezone.pytz.timezone(ms.timezone))
            if ms.schedule_type == 'One-time':
                if (
                    current_datetime_in_timezone.day >= ms.start_date.day
                    and current_datetime_in_timezone.month >= ms.start_date.month
                    and current_datetime_in_timezone.year >= ms.start_date.year
                    and current_datetime_in_timezone.day <= ms.end_date.day
                    and current_datetime_in_timezone.month <= ms.end_date.month
                    and current_datetime_in_timezone.year <= ms.end_date.year
                    and current_datetime_in_timezone.hour == ms.schedule_end_time_hr
                    and current_datetime_in_timezone.minute == ms.schedule_end_time_min
                ):
                    if ms.alerts_ids:
                        for id in ms.alerts_ids:
                            run_rules_for_alert(id)
                        ms.alerts_ids = []
                        ms.save()
            elif ms.schedule_type == 'Recurring':
                if ms.recurrence_pattern == 'Daily':
                    if ms.daily_type == 'Every Weekday':
                        if (
                            current_datetime_in_timezone.day >= ms.start_date.day
                            and current_datetime_in_timezone.month >= ms.start_date.month
                            and current_datetime_in_timezone.year >= ms.start_date.year
                            and current_datetime_in_timezone.hour >= ms.schedule_start_time_hr
                            and current_datetime_in_timezone.minute >= ms.schedule_start_time_min
                        ):
                            if (
                                (
                                    ms.end_date is None
                                    and current_datetime_in_timezone.hour == ms.schedule_end_time_hr
                                    and current_datetime_in_timezone.minute == ms.schedule_end_time_min
                                )
                                or (
                                    ms.end_date is not None
                                    and current_datetime_in_timezone.day <= ms.end_date.day
                                    and current_datetime_in_timezone.month <= ms.end_date.month
                                    and current_datetime_in_timezone.year <= ms.end_date.year
                                    and current_datetime_in_timezone.hour == ms.schedule_end_time_hr
                                    and current_datetime_in_timezone.minute == ms.schedule_end_time_min
                                )
                            ):
                                if current_datetime.weekday() not in [5, 6]:
                                    if ms.alerts_ids:
                                        for id in ms.alerts_ids:
                                            run_rules_for_alert(id)
                                        ms.alerts_ids = []
                                        ms.save()
                    elif ms.daily_type == 'Every Custom Day':
                        if (
                            current_datetime_in_timezone.day >= ms.start_date.day
                            and current_datetime_in_timezone.month >= ms.start_date.month
                            and current_datetime_in_timezone.year >= ms.start_date.year
                            and current_datetime_in_timezone.hour >= ms.schedule_start_time_hr
                            and current_datetime_in_timezone.minute >= ms.schedule_start_time_min
                        ):
                            if (
                                (
                                    ms.end_date is None
                                    and current_datetime_in_timezone.hour == ms.schedule_end_time_hr
                                    and current_datetime_in_timezone.minute == ms.schedule_end_time_min
                                )
                                or (
                                    ms.end_date is not None
                                    and current_datetime_in_timezone.day <= ms.end_date.day
                                    and current_datetime_in_timezone.month <= ms.end_date.month
                                    and current_datetime_in_timezone.year <= ms.end_date.year
                                    and current_datetime_in_timezone.hour == ms.schedule_end_time_hr
                                    and current_datetime_in_timezone.minute == ms.schedule_end_time_min
                                )
                            ):
                                days_difference = (current_datetime - ms.start_date).days
                                if days_difference % ms.every_day_count == 0:
                                    if ms.alerts_ids:
                                        for id in ms.alerts_ids:
                                            run_rules_for_alert(id)
                                        ms.alerts_ids = []
                                        ms.save()
                elif ms.recurrence_pattern == 'Weekly':
                    if (
                        current_datetime_in_timezone.day >= ms.start_date.day
                        and current_datetime_in_timezone.month >= ms.start_date.month
                        and current_datetime_in_timezone.year >= ms.start_date.year
                        and current_datetime_in_timezone.hour >= ms.schedule_start_time_hr
                        and current_datetime_in_timezone.minute >= ms.schedule_start_time_min
                    ):
                        if (
                            (
                                ms.end_date is None
                                and current_datetime_in_timezone.hour == ms.schedule_end_time_hr
                                and current_datetime_in_timezone.minute == ms.schedule_end_time_min
                            )
                            or (
                                ms.end_date is not None
                                and current_datetime_in_timezone.day <= ms.end_date.day
                                and current_datetime_in_timezone.month <= ms.end_date.month
                                and current_datetime_in_timezone.year <= ms.end_date.year
                                and current_datetime_in_timezone.hour == ms.schedule_end_time_hr
                                and current_datetime_in_timezone.minute == ms.schedule_end_time_min
                            )
                        ):
                            current_weekday = current_datetime.strftime('%a')
                            if current_weekday in ms.weekday:
                                if ms.alerts_ids:
                                    for id in ms.alerts_ids:
                                        run_rules_for_alert(id)
                                    ms.alerts_ids = []
                                    ms.save()
                elif ms.recurrence_pattern == 'Monthly':
                    if ms.monthly_type == 'Every Month':
                        if (
                            current_datetime_in_timezone.day >= ms.start_date.day
                            and current_datetime_in_timezone.month >= ms.start_date.month
                            and current_datetime_in_timezone.year >= ms.start_date.year
                            and current_datetime_in_timezone.hour >= ms.schedule_start_time_hr
                            and current_datetime_in_timezone.minute >= ms.schedule_start_time_min
                        ):
                            if (
                                (
                                    ms.end_date is None
                                    and current_datetime_in_timezone.hour == ms.schedule_end_time_hr
                                    and current_datetime_in_timezone.minute == ms.schedule_end_time_min
                                )
                                or (
                                    ms.end_date is not None
                                    and current_datetime_in_timezone.day <= ms.end_date.day
                                    and current_datetime_in_timezone.month <= ms.end_date.month
                                    and current_datetime_in_timezone.year <= ms.end_date.year
                                    and current_datetime_in_timezone.hour == ms.schedule_end_time_hr
                                    and current_datetime_in_timezone.minute == ms.schedule_end_time_min
                                )
                            ):
                                if current_datetime.day == ms.every_month_count:
                                    if ms.alerts_ids:
                                        for id in ms.alerts_ids:
                                            run_rules_for_alert(id)
                                        ms.alerts_ids = []
                                        ms.save()
                    elif ms.monthly_type == 'Every Custom Month Day':
                        if (
                            current_datetime_in_timezone.day >= ms.start_date.day
                            and current_datetime_in_timezone.month >= ms.start_date.month
                            and current_datetime_in_timezone.year >= ms.start_date.year
                            and current_datetime_in_timezone.hour >= ms.schedule_start_time_hr
                            and current_datetime_in_timezone.minute >= ms.schedule_start_time_min
                        ):
                            if (
                                (
                                    ms.end_date is None
                                    and current_datetime_in_timezone.hour == ms.schedule_end_time_hr
                                    and current_datetime_in_timezone.minute == ms.schedule_end_time_min
                                )
                                or (
                                    ms.end_date is not None
                                    and current_datetime_in_timezone.day <= ms.end_date.day
                                    and current_datetime_in_timezone.month <= ms.end_date.month
                                    and current_datetime_in_timezone.year <= ms.end_date.year
                                    and current_datetime_in_timezone.hour == ms.schedule_end_time_hr
                                    and current_datetime_in_timezone.minute == ms.schedule_end_time_min
                                )
                            ):
                                week_days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
                                occurence_of_month = ["First", "Second", "Third", "Fourth", "Fifth"]
                                day_of_week = current_datetime_in_timezone.weekday()
                                occurence = (current_datetime_in_timezone.day - 1) // 7 + 1
                                if (
                                    week_days[day_of_week] == ms.every_custom_month_weekday
                                    and occurence_of_month[occurence - 1] == ms.every_custom_month_day
                                ):
                                    if ms.alerts_ids:
                                        for id in ms.alerts_ids:
                                            run_rules_for_alert(id)
                                        ms.alerts_ids = []
                                        ms.save()
    except Exception as e:
        logger.error(e)
