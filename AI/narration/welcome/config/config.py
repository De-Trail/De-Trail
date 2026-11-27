"""Localized templates; no model call is needed."""
from dataclasses import dataclass


@dataclass(frozen=True)
class WelcomeConfig:
    enabled: bool = True
    default_language: str = 'en'
    polish_template: str = (
        'Witaj! Przed nami wspólny spacer. Dziś odkrywamy miejsce o nazwie '
        '{place_name}. Poznasz jego historie i ciekawostki, dobrane do Twoich '
        'zainteresowań. Ruszajmy!'
    )
    english_template: str = (
        "Welcome! Let’s explore {place_name} together. Along the way, you’ll hear "
        "stories and discover details chosen to match your interests. Let’s get started!"
    )
    polish_fallback: str = (
        'Witaj na wspólnym spacerze! Za chwilę poznasz historie i ciekawostki '
        'związane z Twoją okolicą, dobrane do Twoich zainteresowań. Ruszajmy!'
    )
    english_fallback: str = (
        "Welcome to our walk! Soon you’ll hear stories and discover details about "
        "your surroundings, chosen to match your interests. Let’s get started!"
    )

    def __post_init__(self):
        if self.default_language not in {'pl', 'en'}:
            raise ValueError('Welcome default language must be pl or en')
        for template in (self.polish_template, self.english_template):
            if '{place_name}' not in template:
                raise ValueError('Welcome template must contain {place_name}')
            template.format(place_name='Example')
        if not self.polish_fallback.strip() or not self.english_fallback.strip():
            raise ValueError('Welcome fallback text must not be empty')
