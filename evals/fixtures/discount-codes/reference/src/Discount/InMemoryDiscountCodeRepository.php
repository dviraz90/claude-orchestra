<?php

declare(strict_types=1);

namespace Shop\Discount;

final class InMemoryDiscountCodeRepository implements DiscountCodeRepository
{
    /** @var array<string, DiscountCode> */
    private array $codes = [];

    public function __construct(DiscountCode ...$codes)
    {
        foreach ($codes as $code) {
            $this->codes[$code->code] = $code;
        }
    }

    public function findByCode(string $code): ?DiscountCode
    {
        return $this->codes[strtoupper(trim($code))] ?? null;
    }
}
