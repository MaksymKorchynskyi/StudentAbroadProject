import logging

from django.contrib.staticfiles.storage import HashedFilesMixin
from whitenoise.storage import CompressedManifestStaticFilesStorage

logger = logging.getLogger(__name__)


class NonStrictWhiteNoiseStorage(CompressedManifestStaticFilesStorage):
    # Відсутній у маніфесті файл не валить сторінку з 500-ю помилкою.
    manifest_strict = False
    # Переписувати `import ... from "./modules/x.js"` у JS на хешовані імена,
    # щоб після деплою браузери не тримали старі модулі з кешу (nginx віддає
    # хешовані файли з Cache-Control: immutable).
    support_js_module_import_aggregation = True

    def url(self, name, force=False):
        # Якщо файлу немає ні в маніфесті, ні в STATIC_ROOT (наприклад, шаблон
        # посилається на видалену картинку), повертаємо нехешований URL замість
        # ValueError -> 500 на всій сторінці. collectstatic при цьому лишається
        # суворим: посилання на відсутні файли в CSS/JS валять збірку.
        try:
            return super().url(name, force)
        except ValueError:
            logger.error("Static file %r is missing from the manifest and STATIC_ROOT", name)
            return super(HashedFilesMixin, self).url(name)
