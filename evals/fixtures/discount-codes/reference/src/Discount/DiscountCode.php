<?php

declare(strict_types=1);

namespace Shop\Discount;

final class DiscountCode
{
    public readonly string $code;

    public function __construct(
        string $code,
        public readonly int $percent,
        public readonly ?int $maxDiscountCents = null,
        public readonly ?\DateTimeImmutable $expiresAt = null,
    ) {
        $normalized = strtoupper(trim($code));
        if (preg_match('/^[A-Z0-9]{4,16}$/', $normalized) !== 1) {
            throw new \InvalidArgumentException('Code must be 4-16 letters or digits.');
        }
        if ($percent < 1 || $percent > 100) {
            throw new \InvalidArgumentException('Percent must be between 1 and 100.');
        }
        if ($maxDiscountCents !== null && $maxDiscountCents <= 0) {
            throw new \InvalidArgumentException('Maximum discount must be positive.');
        }
        $this->code = $normalized;
    }

    public function isExpired(\DateTimeImmutable $now): bool
    {
        return $this->expiresAt !== null && $now >= $this->expiresAt;
    }

    public function discountFor(int $subtotalCents): int
    {
        $discount = intdiv($subtotalCents * $this->percent, 100);

        return $this->maxDiscountCents === null ? $discount : min($discount, $this->maxDiscountCents);
    }
}
