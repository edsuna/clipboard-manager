"""System tray indicator via DBus StatusNotifierItem protocol."""

import logging
import os

import gi
gi.require_version("Gtk", "4.0")
from gi.repository import Gio, GLib

log = logging.getLogger(__name__)

# DBus XML interface for StatusNotifierItem
SNI_XML = """
<node>
  <interface name="org.kde.StatusNotifierItem">
    <property name="Category" type="s" access="read"/>
    <property name="Id" type="s" access="read"/>
    <property name="Title" type="s" access="read"/>
    <property name="Status" type="s" access="read"/>
    <property name="IconName" type="s" access="read"/>
    <property name="Menu" type="o" access="read"/>
    <property name="ItemIsMenu" type="b" access="read"/>
    <signal name="NewIcon"/>
    <signal name="NewTitle"/>
    <signal name="NewStatus">
      <arg type="s" name="status"/>
    </signal>
    <method name="Activate">
      <arg type="i" name="x" direction="in"/>
      <arg type="i" name="y" direction="in"/>
    </method>
    <method name="SecondaryActivate">
      <arg type="i" name="x" direction="in"/>
      <arg type="i" name="y" direction="in"/>
    </method>
    <method name="Scroll">
      <arg type="i" name="delta" direction="in"/>
      <arg type="s" name="orientation" direction="in"/>
    </method>
  </interface>
</node>
"""

# DBus XML for the menu (com.canonical.dbusmenu)
DBUSMENU_XML = """
<node>
  <interface name="com.canonical.dbusmenu">
    <property name="Version" type="u" access="read"/>
    <property name="TextDirection" type="s" access="read"/>
    <property name="Status" type="s" access="read"/>
    <property name="IconThemePath" type="as" access="read"/>
    <method name="GetLayout">
      <arg type="i" name="parentId" direction="in"/>
      <arg type="i" name="recursionDepth" direction="in"/>
      <arg type="as" name="propertyNames" direction="in"/>
      <arg type="u" name="revision" direction="out"/>
      <arg type="(ia{sv}av)" name="layout" direction="out"/>
    </method>
    <method name="GetGroupProperties">
      <arg type="ai" name="ids" direction="in"/>
      <arg type="as" name="propertyNames" direction="in"/>
      <arg type="a(ia{sv})" name="properties" direction="out"/>
    </method>
    <method name="GetProperty">
      <arg type="i" name="id" direction="in"/>
      <arg type="s" name="name" direction="in"/>
      <arg type="v" name="value" direction="out"/>
    </method>
    <method name="Event">
      <arg type="i" name="id" direction="in"/>
      <arg type="s" name="eventId" direction="in"/>
      <arg type="v" name="data" direction="in"/>
      <arg type="u" name="timestamp" direction="in"/>
    </method>
    <method name="AboutToShow">
      <arg type="i" name="id" direction="in"/>
      <arg type="b" name="needUpdate" direction="out"/>
    </method>
    <signal name="LayoutUpdated">
      <arg type="u" name="revision"/>
      <arg type="i" name="parent"/>
    </signal>
    <signal name="ItemsPropertiesUpdated">
      <arg type="a(ia{sv})" name="updatedProps"/>
      <arg type="a(ias)" name="removedProps"/>
    </signal>
  </interface>
</node>
"""

MENU_ITEM_SHOW = 1
MENU_ITEM_SETTINGS = 2
MENU_ITEM_QUIT = 3


class TrayIndicator:
    def __init__(self, on_toggle, on_settings, on_quit):
        self._on_toggle = on_toggle
        self._on_settings = on_settings
        self._on_quit = on_quit
        self._bus_name_id = 0
        self._sni_reg_id = 0
        self._menu_reg_id = 0
        self._connection = None
        self._object_path = "/StatusNotifierItem"
        self._menu_path = "/MenuBar"
        self._bus_name = f"org.kde.StatusNotifierItem-{os.getpid()}-1"
        self._revision = 1

    def start(self):
        """Register on the session bus."""
        self._bus_name_id = Gio.bus_own_name(
            Gio.BusType.SESSION,
            self._bus_name,
            Gio.BusNameOwnerFlags.NONE,
            self._on_bus_acquired,
            self._on_name_acquired,
            self._on_name_lost,
        )

    def stop(self):
        if self._connection:
            if self._sni_reg_id:
                self._connection.unregister_object(self._sni_reg_id)
                self._sni_reg_id = 0
            if self._menu_reg_id:
                self._connection.unregister_object(self._menu_reg_id)
                self._menu_reg_id = 0
        if self._bus_name_id:
            Gio.bus_unown_name(self._bus_name_id)
            self._bus_name_id = 0

    def _on_bus_acquired(self, connection, name):
        self._connection = connection

        # Register SNI interface
        sni_info = Gio.DBusNodeInfo.new_for_xml(SNI_XML)
        self._sni_reg_id = connection.register_object(
            self._object_path,
            sni_info.interfaces[0],
            self._handle_sni_method,
            self._handle_sni_get_property,
            None,
        )

        # Register menu interface
        menu_info = Gio.DBusNodeInfo.new_for_xml(DBUSMENU_XML)
        self._menu_reg_id = connection.register_object(
            self._menu_path,
            menu_info.interfaces[0],
            self._handle_menu_method,
            self._handle_menu_get_property,
            None,
        )

    def _on_name_acquired(self, connection, name):
        # Register with the StatusNotifierWatcher
        connection.call(
            "org.kde.StatusNotifierWatcher",
            "/StatusNotifierWatcher",
            "org.kde.StatusNotifierWatcher",
            "RegisterStatusNotifierItem",
            GLib.Variant("(s)", (self._bus_name,)),
            None,
            Gio.DBusCallFlags.NONE,
            -1,
            None,
            self._on_registered,
        )

    def _on_registered(self, connection, result):
        try:
            connection.call_finish(result)
            log.info("Tray indicator registered")
        except Exception:
            log.debug("Failed to register with StatusNotifierWatcher", exc_info=True)

    def _on_name_lost(self, connection, name):
        log.debug("Lost bus name %s", name)

    def _handle_sni_method(self, connection, sender, path, iface, method, params, invocation):
        if method == "Activate":
            GLib.idle_add(self._on_toggle)
            invocation.return_value(None)
        elif method == "SecondaryActivate":
            GLib.idle_add(self._on_toggle)
            invocation.return_value(None)
        elif method == "Scroll":
            invocation.return_value(None)
        else:
            invocation.return_dbus_error("org.freedesktop.DBus.Error.UnknownMethod", "")

    def _handle_sni_get_property(self, connection, sender, path, iface, prop):
        props = {
            "Category": GLib.Variant("s", "ApplicationStatus"),
            "Id": GLib.Variant("s", "clipboard-manager"),
            "Title": GLib.Variant("s", "Clipboard Manager"),
            "Status": GLib.Variant("s", "Active"),
            "IconName": GLib.Variant("s", "edit-paste-symbolic"),
            "Menu": GLib.Variant("o", self._menu_path),
            "ItemIsMenu": GLib.Variant("b", False),
        }
        return props.get(prop)

    def _handle_menu_method(self, connection, sender, path, iface, method, params, invocation):
        if method == "GetLayout":
            layout = self._build_layout()
            result = GLib.Variant.new_tuple(
                GLib.Variant.new_uint32(self._revision),
                layout,
            )
            invocation.return_value(result)
        elif method == "GetGroupProperties":
            ids = params[0]
            result_builder = GLib.VariantBuilder(GLib.VariantType.new("a(ia{sv})"))
            for item_id in ids:
                props = self._get_item_properties(item_id)
                entry = GLib.VariantBuilder(GLib.VariantType.new("(ia{sv})"))
                entry.add_value(GLib.Variant.new_int32(item_id))
                entry.add_value(props)
                result_builder.add_value(entry.end())
            invocation.return_value(GLib.Variant.new_tuple(result_builder.end()))
        elif method == "GetProperty":
            invocation.return_value(GLib.Variant("(v)", (GLib.Variant("s", ""),)))
        elif method == "Event":
            item_id = params[0]
            event_id = params[1]
            if event_id == "clicked":
                self._handle_menu_click(item_id)
            invocation.return_value(None)
        elif method == "AboutToShow":
            invocation.return_value(GLib.Variant("(b)", (False,)))
        else:
            invocation.return_dbus_error("org.freedesktop.DBus.Error.UnknownMethod", "")

    def _handle_menu_get_property(self, connection, sender, path, iface, prop):
        props = {
            "Version": GLib.Variant("u", 3),
            "TextDirection": GLib.Variant("s", "ltr"),
            "Status": GLib.Variant("s", "normal"),
            "IconThemePath": GLib.Variant("as", []),
        }
        return props.get(prop)

    def _build_layout(self):
        """Build the dbusmenu layout tree using GVariantBuilder."""
        builder = GLib.VariantBuilder(GLib.VariantType.new("(ia{sv}av)"))

        # Root id = 0
        builder.add_value(GLib.Variant.new_int32(0))

        # Root properties: children-display = submenu
        props_builder = GLib.VariantBuilder(GLib.VariantType.new("a{sv}"))
        props_builder.add_value(GLib.Variant.new_dict_entry(
            GLib.Variant.new_string("children-display"),
            GLib.Variant.new_variant(GLib.Variant.new_string("submenu")),
        ))
        builder.add_value(props_builder.end())

        # Children array
        children_builder = GLib.VariantBuilder(GLib.VariantType.new("av"))
        for item_id, label in [
            (MENU_ITEM_SHOW, "Show Clipboard"),
            (MENU_ITEM_SETTINGS, "Settings"),
            (MENU_ITEM_QUIT, "Quit"),
        ]:
            child = self._build_menu_item(item_id, label)
            children_builder.add_value(GLib.Variant.new_variant(child))
        builder.add_value(children_builder.end())

        return builder.end()

    def _build_menu_item(self, item_id, label):
        """Build a single menu item variant (ia{sv}av)."""
        builder = GLib.VariantBuilder(GLib.VariantType.new("(ia{sv}av)"))
        builder.add_value(GLib.Variant.new_int32(item_id))

        props = GLib.VariantBuilder(GLib.VariantType.new("a{sv}"))
        props.add_value(GLib.Variant.new_dict_entry(
            GLib.Variant.new_string("label"),
            GLib.Variant.new_variant(GLib.Variant.new_string(label)),
        ))
        props.add_value(GLib.Variant.new_dict_entry(
            GLib.Variant.new_string("enabled"),
            GLib.Variant.new_variant(GLib.Variant.new_boolean(True)),
        ))
        props.add_value(GLib.Variant.new_dict_entry(
            GLib.Variant.new_string("visible"),
            GLib.Variant.new_variant(GLib.Variant.new_boolean(True)),
        ))
        builder.add_value(props.end())

        # No sub-children
        empty = GLib.VariantBuilder(GLib.VariantType.new("av"))
        builder.add_value(empty.end())

        return builder.end()

    def _get_item_properties(self, item_id):
        """Return properties dict variant for a menu item."""
        labels = {
            MENU_ITEM_SHOW: "Show Clipboard",
            MENU_ITEM_SETTINGS: "Settings",
            MENU_ITEM_QUIT: "Quit",
        }
        props = GLib.VariantBuilder(GLib.VariantType.new("a{sv}"))
        label = labels.get(item_id)
        if label:
            props.add_value(GLib.Variant.new_dict_entry(
                GLib.Variant.new_string("label"),
                GLib.Variant.new_variant(GLib.Variant.new_string(label)),
            ))
            props.add_value(GLib.Variant.new_dict_entry(
                GLib.Variant.new_string("enabled"),
                GLib.Variant.new_variant(GLib.Variant.new_boolean(True)),
            ))
            props.add_value(GLib.Variant.new_dict_entry(
                GLib.Variant.new_string("visible"),
                GLib.Variant.new_variant(GLib.Variant.new_boolean(True)),
            ))
        return props.end()

    def _handle_menu_click(self, item_id):
        if item_id == MENU_ITEM_SHOW:
            GLib.idle_add(self._on_toggle)
        elif item_id == MENU_ITEM_SETTINGS:
            GLib.idle_add(self._on_settings)
        elif item_id == MENU_ITEM_QUIT:
            GLib.idle_add(self._on_quit)
