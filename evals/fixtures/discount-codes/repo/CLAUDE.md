# Shop pricing module

PHP 8.1+, PSR-4 (`Shop\` → `src/`, `Shop\Tests\` → `tests/`).

## Rules

1. Every PHP file starts with `declare(strict_types=1);`.
2. Money is always an `int` in cents. Never use floats for money, not even in intermediate steps.
3. Round discounts down to the whole cent (`intdiv`), never up.
4. Classes are `final` unless the plan says otherwise. Value objects are immutable.
5. Validation errors throw a dedicated exception class with a machine-readable `reason`.
6. Tests: PHPUnit 10, one test class per source class, under the matching folder in `tests/`.
   Run them with `vendor/bin/phpunit` (one file: `vendor/bin/phpunit tests/Path/XTest.php`).
7. Don't change public behaviour that the plan doesn't mention. Calls without a discount code
   must keep returning exactly what they return today.
8. Never edit `vendor/`.
