<?php

declare(strict_types=1);

namespace Warehouse;

use AddressLabel\Address;

/** The driver's list of stops: where to go, and who to ask for. */
final class RouteSheet
{
    /** @param list<Address> $stops */
    public function print(array $stops): string
    {
        $sheet = '';
        foreach ($stops as $i => $address) {
            $town = "{$address->postcode} {$address->town}";
            $sheet .= sprintf("%d. %s, %s (%s)\n", $i + 1, $address->street, $town, $address->name);
        }

        return $sheet;
    }
}
