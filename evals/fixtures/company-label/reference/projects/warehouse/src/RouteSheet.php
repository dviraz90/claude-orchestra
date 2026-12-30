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
            $lines = explode("\n", $parcel->label);
            [$street, $town] = array_slice($lines, -2); // a company can stand between the name and the street
            $sheet .= sprintf("%d. %s, %s (%s)\n", $i + 1, $street, $town, $lines[0]);
        }

        return $sheet;
    }
}
