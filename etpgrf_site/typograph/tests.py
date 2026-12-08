from django.conf import settings
from django.test import TestCase, Client, override_settings
from django.urls import reverse
from etpgrf.typograph import Typographer


@override_settings(SECURE_SSL_REDIRECT=False)
class VendorAssetsAndFallbackTestCase(TestCase):
    """
    Тестирование наличия вендорных ассетов и корректности подключения fallback в шаблоне base.html.
    """

    def setUp(self):
        self.client = Client()

    def test_vendor_static_files_exist(self):
        """Проверяем, что все скомпилированные/скопированные локальные файлы присутствуют в статике."""
        static_dir = settings.BASE_DIR.parent / 'public' / 'static'

        required_files = [
            'vendor/bootstrap/bootstrap.min.css',
            'vendor/bootstrap/bootstrap.bundle.min.js',
            'vendor/bootstrap-icons/bootstrap-icons.min.css',
            'vendor/bootstrap-icons/fonts/bootstrap-icons.woff2',
            'vendor/bootstrap-icons/fonts/bootstrap-icons.woff',
            'vendor/htmx/htmx.min.js',
            'vendor/alpinejs/cdn.min.js',
            'codemirror/editor.js',
        ]

        for rel_path in required_files:
            file_path = static_dir / rel_path
            self.assertTrue(
                file_path.exists(),
                f"Файл вендора не найден в статике: {rel_path} (ожидался по пути {file_path})"
            )
            self.assertGreater(
                file_path.stat().st_size,
                0,
                f"Файл вендора пуст: {rel_path}"
            )

    def test_base_template_fallback_tags(self):
        """Проверяем, что главная страница отдает теги с fallback-обработкой ошибок загрузки с CDN."""
        response = self.client.get(reverse('index'))
        self.assertEqual(response.status_code, 200)

        content = response.content.decode('utf-8')

        # Проверка fallback для Bootstrap CSS
        self.assertIn('bootstrap.min.css', content)
        self.assertIn("vendor/bootstrap/bootstrap.min.css", content)

        # Проверка fallback для Bootstrap Icons
        self.assertIn('bootstrap-icons.min.css', content)
        self.assertIn("vendor/bootstrap-icons/bootstrap-icons.min.css", content)

        # Проверка fallback для HTMX
        self.assertIn('htmx.org', content)
        self.assertIn('window.htmx || document.write', content)
        self.assertIn('vendor/htmx/htmx.min.js', content)

        # Проверка fallback для Alpine.js
        self.assertIn('alpinejs', content)
        self.assertIn('vendor/alpinejs/cdn.min.js', content)

        # Проверка fallback для Bootstrap JS
        self.assertIn('bootstrap.bundle.min.js', content)
        self.assertIn('window.bootstrap || document.write', content)
        self.assertIn('vendor/bootstrap/bootstrap.bundle.min.js', content)


@override_settings(SECURE_SSL_REDIRECT=False)
class TypographViewsTestCase(TestCase):
    """
    Базовые тесты функциональности представлений типографа.
    """

    def setUp(self):
        self.client = Client()

    def test_process_text_endpoint(self):
        """Проверка эндпоинта типографирования текста."""
        response = self.client.post(
            reverse('process_text'),
            data={
                'text': 'Тест "кавычек" и предлога в тексте.',
                'langs': 'ru',
                'quotes': 'on',
                'unbreakables': 'on',
            }
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn('X-Processing-Time', response.headers)
        content = response.content.decode('utf-8')
        # Проверяем типографирование кавычек «ёлочки»
        self.assertIn('«кавычек»', content)

    def test_stats_summary_endpoint(self):
        """Проверка эндпоинта сводной статистики."""
        response = self.client.get(reverse('stats_summary'))
        self.assertEqual(response.status_code, 200)

    def test_html_options_require_detection(self):
        """Проверяем, что HTML-операции не применяются без распознавания."""
        response = self.client.post(
            reverse('process_text'),
            data={
                'text': '<div>Тест</div>',
                'langs': 'ru',
                'html_indent': 'on',
                'html_repair': 'on',
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn('&lt;div&gt;Тест&lt;/div&gt;', response.content.decode('utf-8'))

    def test_html_comment_repaired_only_when_enabled(self):
        """Проверяем условное исправление комментария с лишним дефисом."""
        data = {'text': '<!--- комментарий -->', 'langs': 'ru', 'html_detection': 'on'}
        response = self.client.post(reverse('process_text'), data=data)
        self.assertIn('- комментарий', response.content.decode('utf-8'))

        data['html_repair'] = 'on'
        response = self.client.post(reverse('process_text'), data=data)
        self.assertIn('комментарий', response.content.decode('utf-8'))
        self.assertNotIn('---', response.content.decode('utf-8'))

    def test_typographer_html_mode_preserves_html_comments(self):
        """Проверяет сохранение HTML-комментариев в HTML-режиме."""
        source = '<!-- пример --><p>тест<!-- пример --></p>'

        processed = Typographer(process_html=True).process(source)

        self.assertEqual(processed, source)
        self.assertEqual(processed.count('<!--'), 2)

    def test_html_mode_preserves_comments_at_document_boundaries(self):
        """Проверяет сохранение комментариев в начале и конце HTML-документа."""
        source = '<!-- начало --><p>текст</p><!-- конец -->'

        processed = Typographer(process_html=True).process(source)

        self.assertEqual(processed, source)

    def test_html_mode_preserves_multiple_comments_without_touching_markup(self):
        """Проверяет сохранение нескольких HTML-комментариев и разметки документа."""
        source = '<div><!-- первый --><span>текст</span><!-- второй --></div>'

        processed = Typographer(process_html=True).process(source)

        self.assertEqual(processed, source)

    def test_process_text_endpoint_preserves_html_comments(self):
        """Проверяет сохранение HTML-комментариев через пользовательский режим сайта."""
        source = '<!-- пример --><p>тест<!-- пример --></p>'

        response = self.client.post(
            reverse('process_text'),
            data={'text': source, 'langs': 'ru', 'html_detection': 'on'},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content.decode('utf-8'), source)

    def test_seo_metadata_and_sitemap(self):
        """Проверка мета-тегов на главной странице и генерации sitemap.xml."""
        response = self.client.get(reverse('index'))
        self.assertEqual(response.status_code, 200)
        content = response.content.decode('utf-8')
        self.assertIn('<title>Онлайн-типограф', content)
        self.assertIn('name="description"', content)
        self.assertIn('name="keywords"', content)
        self.assertIn('rel="canonical"', content)

        # Проверка sitemap.xml
        sitemap_res = self.client.get('/sitemap.xml')
        self.assertEqual(sitemap_res.status_code, 200)
        sitemap_content = sitemap_res.content.decode('utf-8')
        self.assertIn('<loc>', sitemap_content)
        self.assertIn('http://testserver/', sitemap_content)
