from celery import shared_task
from celery.utils.log import get_task_logger
from .models import Widget
from .serializers import WidgetSerializer
from uldb.celery_dynamic_conditions import task_config

APP_QUEUE = ['veryfast']
APP_AUTOSCALE = {
    'veryfast': '16,1',
}

logger = get_task_logger(__name__)


@task_config(speed='veryfast')
@shared_task
def sync_task_widget_data(org_id):
    logger.info("Starting widget data sync for org %s", org_id)
    results = []
    qs = Widget.objects.filter(customer_id=org_id, status=True)
    for obj in qs:
        try:
            logger.debug("Processing widget %s for org %s", obj.name, org_id)
            obj.data = obj.get_data()
            obj.save()
            results.append(WidgetSerializer(obj).data)
            logger.debug("Successfully processed widget %s for org %s", obj.name, org_id)
        except Exception as inner_e:
            logger.error("Failed to process widget %s for org %s: %s", obj.name, org_id, str(inner_e))
    logger.info("Completed widget data sync for org %s", org_id)
    return {'data': WidgetSerializer(qs, many=True).data, 'message': 'Success'}


@task_config(speed='veryfast')
@shared_task
def sync_task_single_widget_data(org_id, widget_uuid):
    logger.info("Starting single widget data sync for widget %s in org %s", widget_uuid, org_id)
    try:
        widget = Widget.objects.get(uuid=widget_uuid, customer_id=org_id, status=True)
        widget.data = widget.get_data()
        widget.save()
        logger.info("Successfully completed widget data sync for widget %s in org %s", widget_uuid, org_id)
        return True
    except Widget.DoesNotExist:
        logger.error("Failed to sync widget data: Widget with UUID %s not found for org %s", widget_uuid, org_id)
        return False
    except Exception as e:
        logger.error("Failed to sync widget data for widget %s in org %s: %s", widget_uuid, org_id, str(e))
        return False
