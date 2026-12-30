<?php

declare(strict_types=1);

namespace Warehouse;

use AddressLabel\Address;
use AddressLabel\Label;

/** The driver's list of stops: where to go, and who to ask for. */
final class RouteSheet
{
    /** @param list<Address> $stops */
    public function print(array $stops): string
    {
        $sheet = '';
        foreach ($stops as $i => $address) {
            [$name, $street, $town] = (new Label())->lines($address);
            $sheet .= sprintf("%d. %s, %s (%s)\n", $i + 1, $street, $town, $name);
        }

        return $sheet;
    }
}
