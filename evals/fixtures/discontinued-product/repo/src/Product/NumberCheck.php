<?php

declare(strict_types=1);

namespace Shop\Product;

final class NumberCheck
{
    /** A letter and one to four digits, such as A12. */
    public function isValid(string $number): bool
    {
        return preg_match('/^[A-Z]\d{1,4}$/D', $number) === 1;
    }
}
