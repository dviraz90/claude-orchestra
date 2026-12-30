<?php

declare(strict_types=1);

namespace WebShop;

use AddressLabel\Address;

final class AddressBook
{
    /** @var array<string, Address> */
    private array $addresses = [];

    public function save(string $customer, Address $address): void
    {
        $this->addresses[$customer] = $address;
    }

    public function find(string $customer): ?Address
    {
        return $this->addresses[$customer] ?? null;
    }
}
