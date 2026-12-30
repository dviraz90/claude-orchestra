# Parcel tools

PHP 8.1+, PSR-4 (see `composer.json`). One repository, released as a whole:

- `packages/address-label/`: shared package
- `projects/web-shop/`: orders, mails and pages for customers
- `projects/warehouse/`: parcels in the depot and on the vans
- `projects/back-office/`: the office's own lists

## Rules

1. Every PHP file starts with `declare(strict_types=1);`.
2. One class per file, and the file is named after the class.
3. Classes are `final`. Value objects are immutable.
4. Tests: PHPUnit 10, in the `tests/` folder of the package or project. Run them all with `vendor/bin/phpunit`.
   Add new tests in a new file, and leave the existing test files as they are.
5. Never edit `vendor/`.
