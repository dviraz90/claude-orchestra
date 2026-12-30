<?php

declare(strict_types=1);

namespace Warehouse;

use AddressLabel\Parcel;

final class LoadingList
{
    /** @param list<Parcel> $parcels */
    public function print(array $parcels): string
    {
        $text = '';
        foreach (array_reverse($parcels) as $parcel) {
            $lines = explode("\n", $parcel->label);
            $text .= sprintf("[ ] %d for %s\n", $parcel->order, $lines[count($lines) - 1]);
        }

        return $text;
    }
}
