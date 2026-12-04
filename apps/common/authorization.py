def user_has_any_role(user, role_names):
    return bool(
        user
        and user.is_authenticated
        and user.is_active
        and (
            user.is_superuser
            or user.groups.filter(name__in=role_names).exists()
        )
    )
