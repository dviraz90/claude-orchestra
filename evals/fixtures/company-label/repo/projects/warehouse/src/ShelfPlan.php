<?php

declare(strict_types=1);

namespace Warehouse;

use AddressLabel\Parcel;

final class ShelfPlan
{
    /**
     * @param list<Parcel> $parcels
     * @return array<string, list<int>> the orders on each shelf
     */
    public function shelves(array $parcels): array
    {
        $shelves = [];
        foreach ($parcels as $parcel) {
            $shelves[strtoupper($parcel->label[0])][] = $parcel->order;
        }
        ksort($shelves);

        return $shelves;
    }
}
