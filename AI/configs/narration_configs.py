from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field

from configs.cloud_narration_config import CloudFilteringSettings, CloudNarrativeSettings
from schemas import NarrationDetailLevel, NarrationLanguage


class FilteringOllamaSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="FILTERING_OLLAMA_",
        case_sensitive=False,
        extra="ignore"
    )

    model_name: str = Field(
        default="mistral-nemo",
        description="Ollama model name for filtering"
    )

    temperature: float = Field(
        default=0.05,
        ge=0.0,
        le=1.0,
        description="Temperature for filtering (0.0 to 1.0, lower = more deterministic)"
    )

    top_k: int = Field(
        default=20,
        description="Top-k sampling parameter (lower = faster, more deterministic)"
    )

    top_p: float = Field(
        default=0.7,
        ge=0.0,
        le=1.0,
        description="Top-p (nucleus) sampling (lower = faster, more deterministic)"
    )

    num_predict: int = Field(
        default=256,
        description="Maximum tokens to generate (lower = faster)"
    )



class NarrativeGenerationOllamaSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="NARRATIVE_OLLAMA_",
        case_sensitive=False,
        extra="ignore"
    )

    model_name: str = Field(
        default= "mistral-nemo",
        description="Ollama model name for narrative generation"
    )

    temperature: float = Field(
        default=0.2,
        ge=0.0,
        le=1.0,
        description="Temperature for narrative generation (0.0 to 1.0)"
    )

    format: str = Field(
        default="json",
        description="Output format for narrative generation"
    )

    top_k: int = Field(
        default=30,
        description="Top-k sampling parameter"
    )

    top_p: float = Field(
        default=0.8,
        ge=0.0,
        le=1.0,
        description="Top-p (nucleus) sampling"
    )

    num_predict: int = Field(
        default=512,
        description="Maximum tokens to generate"
    )

    repeat_penalty: float = Field(
        default=1.1,
        ge=1.0,
        description="Penalty for repeating tokens"
    )


class NarrationDefaultsConfig(BaseSettings):

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    default_detail_level: NarrationDetailLevel = Field(
        default=NarrationDetailLevel.DETAILED,
        description="Default detail level for narrations"
    )

    default_search_radius: int = Field(
        default=2500,
        description="Default search radius in meters for finding POIs"
    )

    default_language: str = Field(
        default="pl",
        description="Default language code for narrations"
    )

    default_language_name: str = Field(
        default="Polish",
        description="Default language name for narrations"
    )

    ollama_base_url: str = Field(
        default="http://localhost:11434",
        description="Base URL for Ollama API"
    )

    filtering_ollama: FilteringOllamaSettings = Field(
        default_factory=FilteringOllamaSettings,
        description="Configuration settings for filtering Ollama model"
    )

    cloud_filtering: CloudFilteringSettings = Field(
        default_factory=CloudFilteringSettings,
        description="Configuration settings for cloud filtering prompt composition"
    )

    cloud_narrative: CloudNarrativeSettings = Field(
        default_factory=CloudNarrativeSettings,
        description="Configuration settings for cloud narrative generation model"
    )

    narrative_generation_ollama: NarrativeGenerationOllamaSettings = Field(
        default_factory=NarrativeGenerationOllamaSettings,
        description="Configuration settings for narrative generation Ollama model"
    )

    max_narration_length: int = Field(
        default=500,
        description="Maximum length of generated narration in characters"
    )


    generation_timeout: int = Field(
        default=90,
        description="Timeout for narration generation in seconds"
    )

    @property
    def default_language_config(self) -> NarrationLanguage:
        return NarrationLanguage(
            language_name=self.default_language_name,
            language_tag=self.default_language
        )
