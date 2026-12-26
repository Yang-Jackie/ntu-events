from django.db import migrations

# The descriptions are sent to the extraction and reconciliation models with the codes.
FREE_FOOD = (
    "Food or drinks are provided. Leave out only when students must pay for it, including through "
    "a paid ticket, or bring it themselves."
)
PREVIOUS_FREE_FOOD = (
    "Food or drinks are given out and taking part is not paid. Not a potluck, food for sale, or a "
    "meal included in a paid ticket."
)
TOPICS = {
    "COMPUTING_TECHNOLOGY": "Programming, AI, data, cybersecurity, and other software or IT.",
    "SCIENCE_ENGINEERING": (
        "Natural sciences, mathematics, hardware, and engineering other than software."
    ),
    "BUSINESS_FINANCE": "Business, finance, consulting, marketing, and entrepreneurship.",
    "SOCIAL_SCIENCES_HUMANITIES": (
        "Society, politics, psychology, education, languages, history, philosophy, and media."
    ),
    "HEALTH_WELLBEING": "Medicine, physical and mental health, and wellness.",
    "SUSTAINABILITY_ENVIRONMENT": "Climate, conservation, clean energy, and green living.",
}


def clarify(apps, schema_editor):
    del schema_editor
    apps.get_model("events", "EventPerk").objects.filter(code="FREE_FOOD").update(
        description=FREE_FOOD
    )
    topics = apps.get_model("events", "EventTopic").objects
    for code, description in TOPICS.items():
        topics.filter(code=code).update(description=description)


def restore(apps, schema_editor):
    del schema_editor
    apps.get_model("events", "EventPerk").objects.filter(code="FREE_FOOD").update(
        description=PREVIOUS_FREE_FOOD
    )
    apps.get_model("events", "EventTopic").objects.filter(code__in=TOPICS).update(description="")


class Migration(migrations.Migration):
    dependencies = [
        ("events", "0015_seed_opportunity_classifications"),
    ]

    operations = [
        migrations.RunPython(clarify, restore),
    ]
