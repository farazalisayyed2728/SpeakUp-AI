from django.db import migrations


STARTER_MODES = (
    (
        "job-interview",
        "Job interview",
        "Role-based questions with follow-ups.",
        "violet",
        (
            ("Tell me about a project you are proud of.", "easy"),
            ("What interests you about this role?", "easy"),
            ("Describe a time you solved a difficult problem at work or college.", "medium"),
            ("How would you explain a gap or change in your career plans?", "medium"),
            ("Tell me about a decision you made with incomplete information.", "hard"),
            ("Describe a time you disagreed with a manager and how you handled it.", "hard"),
        ),
    ),
    (
        "hr-round",
        "HR round",
        "Strengths, salary and notice-period questions.",
        "teal",
        (
            ("What are two strengths you bring to a team?", "easy"),
            ("What kind of work helps you stay motivated?", "easy"),
            ("What are your expectations for your first 90 days?", "medium"),
            ("How would you discuss your notice period and joining date?", "medium"),
            ("How would you respond if an offer is below your expectations?", "hard"),
            ("Describe a professional setback and what you learned from it.", "hard"),
        ),
    ),
    (
        "self-introduction",
        "Self-introduction",
        "A clear introduction for interviews, placements and new teams.",
        "rose",
        (
            ("Introduce yourself to a new teammate in about one minute.", "easy"),
            ("Share your current role or area of study and one interest.", "easy"),
            ("Give a concise introduction for a campus placement interview.", "medium"),
            ("Connect one project or achievement to the role you want.", "medium"),
            ("Introduce yourself to a senior leader who has only a minute to talk.", "hard"),
            ("Explain a career change as a clear, positive story.", "hard"),
        ),
    ),
    (
        "daily-conversation",
        "Daily conversation",
        "Everyday English at a natural pace.",
        "amber",
        (
            ("Ask a neighbour politely to lower loud music in the evening.", "easy"),
            ("Make small talk with someone while waiting for a meeting.", "easy"),
            ("Explain a delay and agree on a new time with a delivery partner.", "medium"),
            ("Ask a shop assistant to help you compare two products.", "medium"),
            ("Clear up a misunderstanding with a friend without blaming them.", "hard"),
            ("Politely disagree in a group conversation and explain your view.", "hard"),
        ),
    ),
    (
        "public-speaking",
        "Public speaking",
        "Open strong, structure your ideas and land your message.",
        "blue",
        (
            ("Welcome a small group and introduce the topic of a short talk.", "easy"),
            ("Speak for one minute about a skill you recently learned.", "easy"),
            ("Explain one practical way to reduce waste in your community.", "medium"),
            ("Give a short update about a project and its next steps.", "medium"),
            ("Persuade an audience to support a change at your college or workplace.", "hard"),
            ("Present a balanced view on whether hybrid work benefits teams.", "hard"),
        ),
    ),
    (
        "group-discussion",
        "Group discussion",
        "Join in, support your point and make room for others.",
        "green",
        (
            ("Share one benefit of learning in a group.", "easy"),
            ("Build on another person's point about public transport.", "easy"),
            ("Discuss whether college attendance should be fully flexible.", "medium"),
            ("Offer a different view on using phones during meetings.", "medium"),
            ("Bring a discussion back on topic when two people dominate it.", "hard"),
            ("Summarize opposing views and suggest a practical compromise.", "hard"),
        ),
    ),
    (
        "professional-meeting",
        "Professional meeting",
        "Updates, constructive pushback and clear asks.",
        "indigo",
        (
            ("Give a brief update on what you completed this week.", "easy"),
            ("Ask a teammate to clarify an action item and its deadline.", "easy"),
            ("Explain a project delay and propose a revised plan.", "medium"),
            ("Give respectful feedback on a draft that needs more detail.", "medium"),
            ("Push back on an unrealistic deadline with evidence and options.", "hard"),
            ("Present a concise decision request to stakeholders with trade-offs.", "hard"),
        ),
    ),
)


def seed_practice_content(apps, schema_editor):
    PracticeMode = apps.get_model("practice", "PracticeMode")
    PracticePrompt = apps.get_model("practice", "PracticePrompt")
    database = schema_editor.connection.alias

    for mode_order, (slug, name, blurb, theme, prompts) in enumerate(STARTER_MODES):
        mode, _ = PracticeMode.objects.using(database).get_or_create(
            slug=slug,
            defaults={
                "name": name,
                "blurb": blurb,
                "theme": theme,
                "sort_order": mode_order,
                "is_active": True,
            },
        )
        for prompt_order, (text, difficulty) in enumerate(prompts):
            PracticePrompt.objects.using(database).get_or_create(
                mode=mode,
                text=text,
                defaults={
                    "difficulty": difficulty,
                    "sort_order": prompt_order,
                    "is_active": True,
                },
            )


class Migration(migrations.Migration):
    dependencies = [("practice", "0001_initial")]

    operations = [migrations.RunPython(seed_practice_content, migrations.RunPython.noop)]
