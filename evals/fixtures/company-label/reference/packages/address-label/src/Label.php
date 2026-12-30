<?php

declare(strict_types=1);

namespace AddressLabel;

final class Label
{
    /** @return list<string> the lines of the label, from top to bottom */
    public function lines(Address $address): array
    {
        return [
            $address->name,
            ...($address->company === '' ? [] : [$address->company]),
            $address->street,
            "{$address->postcode} {$address->town}",
        ];
    }
}
