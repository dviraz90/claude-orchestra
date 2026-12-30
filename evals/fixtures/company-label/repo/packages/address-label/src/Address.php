<?php

declare(strict_types=1);

namespace AddressLabel;

final class Address
{
    public function __construct(
        public readonly string $name,
        public readonly string $street,
        public readonly string $postcode,
        public readonly string $town,
        public readonly string $company = '',
    ) {
    }
}
