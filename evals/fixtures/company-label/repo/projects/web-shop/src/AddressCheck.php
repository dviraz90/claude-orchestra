<?php

declare(strict_types=1);

namespace WebShop;

use AddressLabel\Address;

final class AddressCheck
{
    /** @return list<string> what the customer still has to fill in */
    public function missing(Address $address): array
    {
        $fields = ['name' => $address->name, 'street' => $address->street, 'postcode' => $address->postcode, 'town' => $address->town];

        return array_keys(array_filter($fields, fn (string $value): bool => trim($value) === ''));
    }
}
