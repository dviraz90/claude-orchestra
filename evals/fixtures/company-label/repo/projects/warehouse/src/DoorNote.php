<?php

declare(strict_types=1);

namespace Warehouse;

use AddressLabel\Parcel;

final class DoorNote
{
    public function print(Parcel $parcel, string $time): string
    {
        [$name] = explode("\n", $parcel->label);

        return "Hello {$name}, we were here at {$time} with order {$parcel->order}.\n";
    }
}
