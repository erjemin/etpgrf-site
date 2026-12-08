from django.contrib import admin
from django import forms
from django.forms import Textarea
import html
from djlint.api import format_text, load_config
from etpgrf.typograph import Typographer
from .models import Post


# ============================================================================
# МИКСИНЫ ДЛЯ АДМИНКИ
# ============================================================================
class CodeMirrorFormMixin(forms.ModelForm):
    """
    Миксин для форм с поддержкой CodeMirror редактора.

    Предоставляет:
    - Готовый Media класс с CSS и JS для CodeMirror
    - Helper метод setup_codemirror_field() для конфигурации полей
    - Базовые атрибуты для активации CodeMirror

    Использование:
        class MyForm(CodeMirrorFormMixin):
            class Meta:
                model = MyModel
                fields = (...)

            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                self.setup_codemirror_field('field_name', 'json', 'codemirror-width-l')
    """
    # ===== MEDIA КЛАСС ДЛЯ CODEMIRROR =====
    class Media:
        """Подключаем CSS и JS для CodeMirror редактора"""
        css = {
            'all': ('codemirror/codemirror-styles.css',)  # Стили для CodeMirror
        }
        js = (
            'codemirror/editor-admin.js',              # Основной CodeMirror
            'codemirror/codemirror-patch.js',    # Патч для управления высотой/шириной
        )

    # ===== БАЗОВЫЕ АТРИБУТЫ CODEMIRROR =====
    CODEMIRROR_ATTRS_BASE = {
        'data-codemirror-editor': '1',
        'data-width': '100%',  # Ширина для патча (100% займет полную ширину)
    }

    def setup_codemirror_field(self, field_name: str, language: str = 'text', css_class: str = 'codemirror-width-l'):
        """
        Конфигурирует поле для использования CodeMirror редактором.

        Применяет Textarea виджет с нужными атрибутами и CSS классами для CodeMirror.

        Args:
            field_name: Имя поля в форме (например, 's_label')
            language: Язык для подсветки синтаксиса (text, json, html, url и т.д.)
            css_class: CSS класс для управления размерами (codemirror-width-s, codemirror-width-l и т.д.)

        Пример:
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                self.setup_codemirror_field('s_label', 'text', 'codemirror-width-xl codemirror-no-lines')
                self.setup_codemirror_field('j_metadata', 'json', 'codemirror-width-l')
        """
        # Собираем атрибуты для поля
        attrs = {
            **self.CODEMIRROR_ATTRS_BASE,
            'data-language': language,
            'class': css_class,
        }

        # Применяем Textarea виджет с атрибутами
        self.fields[field_name].widget = Textarea(attrs=attrs)

# ============================================================================
# ФОРМА ДЛЯ АДМИНКИ
# ============================================================================
class PostAdminForm(CodeMirrorFormMixin):
    """Форма публикации с CodeMirror для текстовых полей модели Post."""
    # Виртуальные поля для настройки типографа
    etp_enable = forms.BooleanField(
        label="Включить типограф",
        initial=False,
        required=False,
        help_text="Включить автоматическую типографику для HTML полей (заголовок, тизер, контент)&nbsp;&nbsp;&nbsp;"
    )
    etp_language = forms.ChoiceField(
        label="Язык типографики",
        choices=[('ru', 'Русский'), ('en', 'English'), ('ru,en', 'Ru + En')],
        initial='ru',
        required=False
    )
    etp_quotes = forms.BooleanField(
        label="Кавычки",
        initial=True,
        required=False,
        help_text="Заменять кавычки<br/>(«ёлочки» для русского, “лапки” для английского)&nbsp;&nbsp;&nbsp;"
    )
    etp_hyphenation = forms.BooleanField(
        label="Расставлять переносы",
        initial=True,
        required=False,
        help_text="Расставлять мягкие переносы (&amp;shy;)&nbsp;&nbsp;&nbsp;<br/>"
                  "в словах длиннее <b>14</b> символов&nbsp;&nbsp;&nbsp;"
    )
    etp_sanitize = forms.BooleanField(
        label="Очистка HTML",
        initial=False,
        required=False,
        help_text="Удалять весь HTML из исходного текста&nbsp;&nbsp;&nbsp;"
    )
    etp_hanging_punctuation = forms.BooleanField(
        label="Висячая пунктуация",
        initial=False,
        required=False,
        help_text="Выносить пунктуацию в начало строк<br/>&nbsp;&nbsp;&nbsp;"
                  "(только для заголовков... для тизера и контента отключается автоматически)&nbsp;&nbsp;&nbsp;"
    )
    etp_mode = forms.ChoiceField(
        label="Режим вывода",
        choices=[('mixed', 'Смешанный (Mixed)'), ('unicode', 'Юникод (Unicode)'), ('mnemonic', 'Мнемоники')],
        initial='mixed',
        required=False,
        help_text="Формат спецсимволов (например, кавычек, тире, многоточий) в&nbsp;HTML: смешанный, юникod"
                  "&nbsp;или мнемоники&nbsp;&nbsp;&nbsp;"
    )
    format_indent = forms.BooleanField(
        label="Расставить отступы (HTML-верстка лесенкой)",
        initial=False,
        required=False,
        help_text="После обработки типографом отформатировать HTML через djlint с отступом два пробела.",
    )

    class Meta:
        model = Post
        # Используем поля в форме
        fields = (
            # Виртуальные для типографики
            'etp_enable', 'etp_language', 'etp_quotes', 'etp_hyphenation',
            'etp_sanitize', 'etp_hanging_punctuation', 'etp_mode',
            'format_indent',
            # Реальные поля из модели
            'title', 'slug', 'post_type', 'is_published', 'published_at',
            'image', 'excerpt', 'content', 'seo_title',
            'seo_description', 'seo_keywords',
        )

    def __init__(self, *args, **kwargs):
        """Настраивает CodeMirror только для существующих текстовых полей Post."""
        super().__init__(*args, **kwargs)
        field_options = {
            'title': ('html', 'codemirror-width-l codemirror-no-lines'),
            'slug': ('text', 'codemirror-width-l codemirror-no-lines'),
            'excerpt': ('html', 'codemirror-width-xl codemirror-min-height-5'),
            'content': ('html', 'codemirror-width-xl codemirror-min-height-10'),
            'seo_title': ('text', 'codemirror-width-l codemirror-no-lines codemirror-min-height-2'),
            'seo_keywords': ('text', 'codemirror-width-l codemirror-no-lines codemirror-min-height-2'),
            'seo_description': ('text', 'codemirror-width-l codemirror-no-lines codemirror-min-height-2'),
        }
        for field_name, (language, css_class) in field_options.items():
            self.setup_codemirror_field(field_name, language, css_class)

    def clean(self):
        """Применяет выбранные типографику и форматирование HTML перед сохранением."""
        cleaned_data = super().clean()
        if cleaned_data.get('etp_enable'):
            title_typo = Typographer(
                langs=cleaned_data.get('etp_language') or 'ru',
                process_html=False,
                quotes=cleaned_data.get('etp_quotes', True),
                hyphenation=cleaned_data.get('etp_hyphenation', True),
                sanitizer='etp' if cleaned_data.get('etp_sanitize') else None,
                hanging_punctuation='both' if cleaned_data.get('etp_hanging_punctuation') else None,
                mode=cleaned_data.get('etp_mode') or 'mixed',
            )
            value = cleaned_data.get('title')
            if value:
                cleaned_data['title'] = title_typo.process(value)

            typo = Typographer(
                langs=cleaned_data.get('etp_language') or 'ru',
                process_html=True,
                quotes=cleaned_data.get('etp_quotes', True),
                hyphenation=cleaned_data.get('etp_hyphenation', True),
                sanitizer='etp' if cleaned_data.get('etp_sanitize') else None,
                hanging_punctuation='both' if cleaned_data.get('etp_hanging_punctuation') else None,
                mode=cleaned_data.get('etp_mode') or 'mixed',
            )

            for field_name in ('excerpt', 'content'):
                value = cleaned_data.get(field_name)
                if value:
                    cleaned_data[field_name] = typo.process(value)

        if cleaned_data.get('format_indent'):
            config = load_config(
                profile='html',
                indent=2,
                no_indent_inner_html=True,
                max_attribute_length=600,
                max_line_length=650,
            )
            for field_name in ('title', 'excerpt', 'content'):
                value = cleaned_data.get(field_name)
                if value:
                    cleaned_data[field_name] = format_text(config, value)
        return cleaned_data



@admin.register(Post)
class PostAdmin(admin.ModelAdmin):
    form = PostAdminForm
    list_display = ('clean_title', 'post_type', 'is_published', 'published_at', 'updated_at')
    list_filter = ('post_type', 'is_published', 'published_at')
    search_fields = ('title', 'content', 'slug')
    prepopulated_fields = {'slug': ('title',)} 
    date_hierarchy = 'published_at'
    readonly_fields = ('updated_at',)
    
    fieldsets = (
        (None, {
            'fields': ('title', 'slug', 'post_type', 'is_published', 'published_at', 'updated_at')
        }),
        (
            'Типографика (etpgrf)',
            {
                'classes': ('collapse',),
                'description': 'Автоматическая расстановка неразрывных пробелов, кавычек и переносов при сохранении.',
                'fields': (
                    'etp_enable',
                    ('etp_language', 'etp_mode'),
                    ('etp_quotes', 'etp_hyphenation'),
                    ('etp_sanitize', 'etp_hanging_punctuation'),
                    'format_indent',
                ),
            },
        ),
        ('Контент', {
            'fields': ('image', 'excerpt', 'content')
        }),
        ('SEO', {
            'fields': ('seo_title', 'seo_description', 'seo_keywords'),
            'classes': ('collapse',)
        }),
    )

    @admin.display(description='Заголовок', ordering='title')
    def clean_title(self, obj):
        """Отображает заголовок без HTML-сущностей (&nbsp; -> пробел)."""
        return html.unescape(obj.title)
