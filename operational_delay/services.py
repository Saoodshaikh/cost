import logging

import requests
from django.conf import settings

logger = logging.getLogger(__name__)


def get_siteops_base_url():
    return getattr(settings, 'SITEOPS_PLATFORM_BASE_URL', '')


def fetch_shifts_from_siteops(params=None):
    base_url = get_siteops_base_url()
    if not base_url:
        logger.error("SITEOPS_PLATFORM_BASE_URL is not configured")
        return []

    url = f"{base_url.rstrip('/')}/api/v1/shifts/"
    try:
        response = requests.get(url, params=params, timeout=30)
        response.raise_for_status()
        return response.json()
    except requests.RequestException as e:
        logger.error("Failed to fetch shifts from SiteOps Platform: %s", str(e))
        return []


def fetch_shift_detail_from_siteops(shift_id):
    base_url = get_siteops_base_url()
    if not base_url:
        logger.error("SITEOPS_PLATFORM_BASE_URL is not configured")
        return None

    url = f"{base_url.rstrip('/')}/api/v1/shifts/{shift_id}/"
    try:
        response = requests.get(url, timeout=30)
        response.raise_for_status()
        return response.json()
    except requests.RequestException as e:
        logger.error("Failed to fetch shift %s from SiteOps Platform: %s", shift_id, str(e))
        return None


def fetch_vehicles_from_siteops(params=None):
    base_url = get_siteops_base_url()
    if not base_url:
        logger.error("SITEOPS_PLATFORM_BASE_URL is not configured")
        return []

    url = f"{base_url.rstrip('/')}/api/v1/vehicles/"
    try:
        response = requests.get(url, params=params, timeout=30)
        response.raise_for_status()
        return response.json()
    except requests.RequestException as e:
        logger.error("Failed to fetch vehicles from SiteOps Platform: %s", str(e))
        return []
