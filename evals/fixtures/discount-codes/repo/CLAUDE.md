# Shop pricing module

PHP 8.1+, PSR-4 (`Shop\` → `src/`, `Shop\Tests\` → `tests/`).

## Rules

1. Every PHP file starts with `declare(strict_types=1);`.
2. Money is always an `int` in cents. Never use floats for money, not even in intermediate steps.
3. Round discounts down to the whole cent (`intdiv`), never up.
4. Classes are `final` unless the plan says otherwise. Value objects are immutable.
5. Business-rule errors (such as a rejected discount code) throw a dedicated exception class with a
   machine-readable `reason`. Invalid constructor arguments throw `\InvalidArgumentException`.
6. Tests: PHPUnit 10, under `tests/` in the folder that mirrors the source class's folder in `src/`.
   A source class may have more than one test class (for example one per feature).
   Run them with `vendor/bin/phpunit` (one file: `vendor/bin/phpunit tests/Path/XTest.php`).
7. Don't change public behaviour that the plan doesn't mention. Calls without a discount code
   must keep returning exactly what they return today.
8. Never edit `vendor/`.
