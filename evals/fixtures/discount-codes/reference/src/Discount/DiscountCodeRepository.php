<?php

declare(strict_types=1);

namespace Shop\Discount;

interface DiscountCodeRepository
{
    public function findByCode(string $code): ?DiscountCode;
}
