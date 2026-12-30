<?php

declare(strict_types=1);

namespace Warehouse;

use AddressLabel\Parcel;

final class ParcelScan
{
    /** @param list<Parcel> $parcels */
    public function find(array $parcels, int $order): ?Parcel
    {
        foreach ($parcels as $parcel) {
            if ($parcel->order === $order) {
                return $parcel;
            }
        }

        return null;
    }
}
