import json
import time
from pymobiledevice3.lockdown import create_using_usbmux
from pymobiledevice3.remote.core_device.device_info import DeviceInfoService, select_display
from pymobiledevice3.remote.core_device.hid_service import IndigoHIDService
from pymobiledevice3.remote.userspace_tunnel import UserspaceRsdTunnel
from pymobiledevice3.services.mobile_image_mounter import PersonalizedImageMounter
from pymobiledevice3.services.springboard import SpringBoardServicesService
from pymobiledevice3.usbmux import list_devices


class ExperimentError(Exception):
    pass


def report(**fields):
    print(json.dumps(fields), flush=True)


class MissingUSBDevice(ExperimentError):
    pass


async def discover():
    started = time.perf_counter()
    devices = [device for device in await list_devices() if device.is_usb]
    report(usb_count=len(devices), discovery_ms=(time.perf_counter() - started) * 1000)
    if not devices:
        raise MissingUSBDevice("No iPhone detected over USB. Reconnect and unlock the phone")
    if len(devices) != 1:
        raise ExperimentError("Connect exactly one authorized iPhone over USB")
    return devices[0].serial


async def inspect_device(serial):
    started = time.perf_counter()
    lockdown = await create_using_usbmux(serial=serial, autopair=False, connection_type="USB")
    async with lockdown as phone:
        if not phone.paired or not (phone.product_type or "").startswith("iPhone"):
            raise ExperimentError("A previously trusted iPhone is required")
        report(trusted_session_ms=(time.perf_counter() - started) * 1000,
               model=phone.product_type, ios=phone.product_version, build=phone.product_build_version)
        async with PersonalizedImageMounter(phone) as mounter:
            enabled = await mounter.query_developer_mode_status()
            images = await mounter.list_images()
        image = next((item for item in images if item.get("MountPath") == "/System/Developer"), {})
        build = (image.get("PersonalizedImageVersionInfo") or {}).get("ProductBuildVersion")
        report(developer_mode=enabled, ddi_mounted=bool(image), ddi_build=build)
        try:
            screen = await phone.get_value(domain="com.apple.mobile.iTunes")
            report(panel_pixels=[screen["ScreenWidth"], screen["ScreenHeight"]],
                   scale=screen["ScreenScaleFactor"])
        except Exception as error:
            report(panel_query_error=type(error).__name__)
        try:
            async with SpringBoardServicesService(phone) as springboard:
                orientation = await springboard.get_interface_orientation()
                report(interface_orientation=orientation.name)
        except Exception as error:
            report(orientation_query_error=type(error).__name__)
        return enabled and bool(image)


async def geometry(info):
    display = select_display(await info.get_display_info())
    width, height = display["currentMode"]["size"]
    rotation = display["currentOrientation"]
    if display.get("external") or rotation != "rot0" or not 0 < width < height:
        raise ExperimentError("Use the built-in display in native portrait orientation")
    return width, height, rotation
