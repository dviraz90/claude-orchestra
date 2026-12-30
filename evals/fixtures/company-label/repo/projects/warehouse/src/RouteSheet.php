<?php

declare(strict_types=1);

namespace Warehouse;

use AddressLabel\Parcel;

/** The driver's list of stops: where to go, and who to ask for. */
final class RouteSheet
{
    /** @param list<Parcel> $parcels */
    public function print(array $parcels): string
    {
        $sheet = '';
        foreach ($parcels as $i => $parcel) {
            [$name, $street, $town] = explode("\n", $parcel->label);
            $sheet .= sprintf("%d. %s, %s (%s)\n", $i + 1, $street, $town, $name);
        }

        return $sheet;
    }
}
