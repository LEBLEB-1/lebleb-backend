from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.db import transaction

from .roles import REGISTERED_USERS


@transaction.atomic
def register_user(**validated_data):
    password = validated_data.pop("password")
    user = get_user_model().objects.create_user(
        password=password,
        **validated_data,
    )
    registered_users = Group.objects.get(name=REGISTERED_USERS)
    user.groups.add(registered_users)
    return user
