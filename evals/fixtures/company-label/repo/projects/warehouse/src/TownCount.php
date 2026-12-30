<?php

declare(strict_types=1);

namespace Warehouse;

use AddressLabel\Parcel;

final class TownCount
{
    /**
     * @param list<Parcel> $parcels
     * @return array<string, int>
     */
    public function count(array $parcels): array
    {
        $towns = array_map(fn (Parcel $parcel): string => substr((string) strrchr($parcel->label, "\n"), 1), $parcels);

        return array_count_values($towns);
    }
}
