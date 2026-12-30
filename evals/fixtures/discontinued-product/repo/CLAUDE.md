# Household goods shop

PHP 8.1+, PSR-4 (`Shop\` → `src/`, `Shop\Tests\` → `tests/`).

## Rules

1. Every PHP file starts with `declare(strict_types=1);`.
2. Money is always an `int` in cents. Never use floats for money.
3. One class per file, and the file is named after the class.
4. Classes are `final`. Value objects are immutable.
5. The shop's pages and stores come from `App::get()`, which fills in their constructors. Tests get them there too.
6. Tests: PHPUnit 10, under `tests/` in the folder that mirrors the source class's folder in `src/`.
   Run them with `vendor/bin/phpunit` (one file: `vendor/bin/phpunit tests/Path/XTest.php`).
   Add new tests in a new file, and leave the existing test files as they are.
7. Never edit `vendor/`.
