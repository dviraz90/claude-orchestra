<?php

declare(strict_types=1);

namespace Shop\Tests\Discount;

use PHPUnit\Framework\TestCase;
use Shop\Discount\DiscountCode;
use Shop\Discount\InMemoryDiscountCodeRepository;

final class InMemoryDiscountCodeRepositoryTest extends TestCase
{
    public function testFindsIgnoringCase(): void
    {
        $repo = new InMemoryDiscountCodeRepository(new DiscountCode('SUMMER26', 20));
        self::assertSame('SUMMER26', $repo->findByCode(' summer26 ')?->code);
        self::assertNull($repo->findByCode('OTHER'));
    }
}
