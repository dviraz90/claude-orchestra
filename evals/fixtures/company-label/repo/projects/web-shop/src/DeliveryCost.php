<?php

declare(strict_types=1);

namespace WebShop;

use AddressLabel\Address;

final class DeliveryCost
{
    /** The islands have postcodes that start with 9. */
    public function cents(Address $address): int
    {
        return str_starts_with($address->postcode, '9') ? 1250 : 495;
    }
}
