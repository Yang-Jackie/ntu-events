from django.db import migrations

# The descriptions are sent to the extraction and reconciliation models with the codes.
CLASSIFICATIONS = {
    "EventCategory": [
        (
            "LEARN",
            "Learn",
            "Gain knowledge or a skill: workshops, talks, courses, conferences, study or research "
            "projects, and fellowships.",
        ),
        (
            "COMPETE",
            "Compete",
            "Take part in a contest: hackathons, CTFs, case competitions, and tournaments.",
        ),
        (
            "CAREER",
            "Career",
            "Get closer to a job: company and industry events, meeting employers, interview "
            "preparation, internships, and scholarships.",
        ),
        (
            "FUN",
            "Fun",
            "Come mainly to enjoy yourself: parties, festivals, fairs, movie nights, "
            "performances, arts and crafts, and casual sports.",
        ),
        (
            "APPLY_JOIN",
            "Apply & Join",
            "Apply, audition, or sign up for an ongoing role, membership, or team: clubs, "
            "committees, sports teams, and project groups. Reserving a place at a one-off "
            "activity does not count.",
        ),
        (
            "COMMUNITY",
            "Community",
            "Come mainly to meet people, help out, or have a say: orientation, welcome sessions, "
            "volunteering, meetups, general meetings, and elections.",
        ),
        (
            "OTHERS",
            "Others",
            "Only when no other category fits, such as a survey or an item collection.",
        ),
    ],
    "EventPerk": [
        (
            "FREE_FOOD",
            "Free food",
            "Food or drinks are given out and taking part is not paid. Not a potluck, food for "
            "sale, or a meal included in a paid ticket.",
        ),
        (
            "FREE_GIFTS",
            "Free gifts",
            "Everyone who takes part gets an item, such as a goodie bag, merchandise, or a "
            "welfare pack, while stocks last.",
        ),
        ("PRIZES", "Prizes", "Prizes for winning or placing in a contest or performance."),
        ("LUCKY_DRAW", "Lucky draw", "Prizes won by chance: draws, raffles, and giveaways."),
    ],
}
TOPIC_LABELS = {
    "COMPUTING_TECHNOLOGY": ("Computing", "Computing and technology"),
    "SUSTAINABILITY_ENVIRONMENT": ("Sustainability", "Sustainability and environment"),
}
# These describe an activity or a community, which categories now cover, or nothing at all.
REMOVED_TOPICS = [
    ("ARTS_CULTURE", "Arts and culture", 3),
    ("SPORTS_RECREATION", "Sports and recreation", 6),
    ("COMMUNITY_STUDENT_LIFE", "Community and student life", 8),
    ("INTERNATIONAL_EXCHANGE", "International exchange", 9),
    ("OTHER", "Other", 10),
]


def seed(apps, schema_editor):
    del schema_editor
    for model_name, values in CLASSIFICATIONS.items():
        model = apps.get_model("events", model_name)
        for sort_order, (code, label, description) in enumerate(values):
            model.objects.create(
                code=code, label=label, description=description, sort_order=sort_order
            )
    topics = apps.get_model("events", "EventTopic").objects
    for code, (label, _previous) in TOPIC_LABELS.items():
        topics.filter(code=code).update(label=label)
    topics.filter(code__in=[code for code, _label, _order in REMOVED_TOPICS]).delete()


def unseed(apps, schema_editor):
    del schema_editor
    for model_name, values in CLASSIFICATIONS.items():
        codes = [code for code, _label, _description in values]
        apps.get_model("events", model_name).objects.filter(code__in=codes).delete()
    topics = apps.get_model("events", "EventTopic").objects
    for code, (_label, previous) in TOPIC_LABELS.items():
        topics.filter(code=code).update(label=previous)
    for code, label, sort_order in REMOVED_TOPICS:
        topics.create(code=code, label=label, sort_order=sort_order)


class Migration(migrations.Migration):
    dependencies = [
        ("events", "0014_opportunity_fields"),
    ]

    operations = [
        migrations.RunPython(seed, unseed),
    ]
