<?php

declare(strict_types=1);

namespace Shop\Discount;

final class InvalidDiscountCode extends \DomainException
{
    private function __construct(public readonly string $reason, string $message)
    {
        parent::__construct($message);
    }

    public static function unknown(string $code): self
    {
        return new self('unknown', sprintf('Discount code "%s" does not exist.', $code));
    }

    public static function expired(string $code): self
    {
        return new self('expired', sprintf('Discount code "%s" has expired.', $code));
    }
}
