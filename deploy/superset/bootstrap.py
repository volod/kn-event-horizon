"""Bring the metadata database of Superset to the state of this image. Every step can run again.

It applies the migrations of Superset, writes the three roles, the `analytics` connection and the
admin login. Dashboards, other users and saved queries stay. make superset-up runs it.
"""

import json
from typing import Any
from uuid import UUID

from superset.app import create_app

ADMIN = "admin"
CONNECTION = "analytics"
# Exported dashboards name their connection by UUID, so it is the same in every installation.
CONNECTION_UUID = UUID("7c0b6a52-6b7d-4a0e-9f0e-0d5b6c1f7a31")
# An analyst keeps the state of filters and links, and changes no shared content.
ANALYST_WRITES = {
    "DashboardFilterStateRestApi",
    "DashboardPermalinkRestApi",
    "ExploreFormDataRestApi",
    "ExplorePermalinkRestApi",
    "SavedQuery",
    "SqlLabPermalinkRestApi",
}
ANALYST_ACTIONS_REFUSED = {
    "can_import_",
    "can_upload",
    "can_tag",
    "can_bulk_create",
    "can_delete_embedded",
    "can_export_as_example",
    "can_put_chart_customizations",
}
# Superset gives these to every user. Only the admin manages accounts and uploads files.
ADMIN_ONLY = {("can_upload", "Database")}
ADMIN_VIEWS = {"UserRegistrationsRestAPI"}
# The login page needs its texts before anyone signs in. Without this right it shows English.
ANONYMOUS = ("can_language_pack", "Superset")


def write_connection() -> Any:
    from superset import db
    from superset.models.core import Database
    from superset_config import ANALYTICS_URI

    database = db.session.query(Database).filter_by(uuid=CONNECTION_UUID).one_or_none()
    if database is None:
        database = Database(uuid=CONNECTION_UUID)
        db.session.add(database)
    database.database_name = CONNECTION
    database.set_sqlalchemy_uri(ANALYTICS_URI)
    database.expose_in_sqllab = True
    database.allow_run_async = False
    database.allow_ctas = database.allow_cvas = database.allow_dml = False
    database.allow_file_upload = False
    database.extra = json.dumps({"allows_virtual_table_explore": True})
    db.session.commit()
    return database


def write_roles(database: Any) -> None:
    from superset import db, security_manager

    catalog = database.get_default_catalog()
    schema = security_manager.get_schema_perm(database.database_name, catalog, "analytics")
    data_access = security_manager.add_permission_view_menu("schema_access", schema)

    def shared(permission: Any) -> bool:
        named = (permission.permission.name, permission.view_menu.name)
        return named not in ADMIN_ONLY and named[1] not in ADMIN_VIEWS

    def sql_lab(permission: Any) -> bool:
        return security_manager._is_sql_lab_pvm(permission)

    def analyst(permission: Any) -> bool:
        action, view = permission.permission.name, permission.view_menu.name
        if (
            not shared(permission)
            or action in ANALYST_ACTIONS_REFUSED
            or (action == "can_write" and view not in ANALYST_WRITES)
        ):
            return False
        return security_manager._is_gamma_pvm(permission) or sql_lab(permission)

    def author(permission: Any) -> bool:
        if permission.permission.name in {"all_database_access", "all_datasource_access"}:
            return False
        return shared(permission) and (
            security_manager._is_alpha_pvm(permission) or sql_lab(permission)
        )

    permissions = security_manager._get_all_pvms()
    for name, rule in (("analyst_read", analyst), ("dashboard_author", author)):
        security_manager.set_role(name, rule, permissions)
        security_manager.add_permission_role(security_manager.find_role(name), data_access)
    security_manager.set_role(
        security_manager.auth_role_public,
        lambda item: (item.permission.name, item.view_menu.name) == ANONYMOUS,
        permissions,
    )
    db.session.commit()


def write_admin() -> None:
    from superset import security_manager
    from superset_config import _secret

    password = _secret("superset_admin_password")
    role = security_manager.find_role("Admin")
    user = security_manager.find_user(ADMIN)
    if user is None:
        user = security_manager.add_user(
            ADMIN, "KN", "Admin", "admin@localhost", role, password=password
        )
        if not user:
            raise RuntimeError("could not create the admin login")
    else:
        security_manager.reset_password(user.id, password)


def main() -> None:
    app = create_app()
    with app.app_context():
        from flask_migrate import upgrade
        from superset import appbuilder, security_manager

        upgrade(directory="/app/superset/migrations")
        appbuilder.add_permissions(update_perms=True)
        security_manager.sync_role_definitions()
        write_roles(write_connection())
        write_admin()


if __name__ == "__main__":
    main()
