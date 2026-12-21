<?php

declare(strict_types=1);

namespace Shop\Tests\Hidden;

use PHPUnit\Framework\TestCase;
use Shop\Cart\Cart;
use Shop\Cart\LineItem;
use Shop\Discount\DiscountCode;
use Shop\Discount\InMemoryDiscountCodeRepository;
use Shop\Discount\InvalidDiscountCode;
use Shop\Pricing\OrderTotal;
use Shop\Pricing\TotalBreakdown;

/** Hidden acceptance tests: the team never sees these. One test per acceptance criterion. */
final class DiscountAcceptanceTest extends TestCase
{
    private \DateTimeImmutable $now;

    protected function setUp(): void
    {
        $this->now = new \DateTimeImmutable('2026-06-01 12:00:00');
    }

    private function cart(int $cents): Cart
    {
        $cart = new Cart();
        $cart->add(new LineItem('X', $cents, 1));

        return $cart;
    }

    private function total(int $cents, string $code, DiscountCode ...$codes): TotalBreakdown
    {
        return (new OrderTotal(new InMemoryDiscountCodeRepository(...$codes)))
            ->calculate($this->cart($cents), $code, $this->now);
    }

    public function testAc1PercentRoundedDown(): void
    {
        $t = $this->total(9999, 'SAVE15', new DiscountCode('SAVE15', 15));
        self::assertSame(1499, $t->discountCents); // 1499.85 rounds down
    }

    public function testAc1Cap(): void
    {
        $t = $this->total(30000, 'HALF', new DiscountCode('HALF', 50, 2000));
        self::assertSame(2000, $t->discountCents);
        self::assertSame(0, $t->shippingCents);
        self::assertSame(28000, $t->totalCents);
    }

    public function testAc2ShippingUsesDiscountedSubtotal(): void
    {
        $t = $this->total(21000, 'TENOFF', new DiscountCode('TENOFF', 10));
        self::assertSame(2100, $t->discountCents);
        self::assertSame(1500, $t->shippingCents);
        self::assertSame(20400, $t->totalCents);
    }

    public function testAc2FullDiscountHasNoShipping(): void
    {
        $t = $this->total(5000, 'FREE100', new DiscountCode('FREE100', 100));
        self::assertSame(0, $t->shippingCents);
        self::assertSame(0, $t->totalCents);
    }

    public function testAc3SubtotalStaysUndiscounted(): void
    {
        $t = $this->total(10000, 'TENOFF', new DiscountCode('TENOFF', 10));
        self::assertSame(10000, $t->subtotalCents);
        self::assertSame(1000, $t->discountCents);
        self::assertSame(10500, $t->totalCents);
    }

    public function testAc4CaseAndWhitespaceInsensitive(): void
    {
        $code = new DiscountCode('summer26', 20);
        self::assertSame('SUMMER26', $code->code);
        $t = $this->total(10000, '  Summer26 ', $code);
        self::assertSame(2000, $t->discountCents);
    }

    public function testAc5Unknown(): void
    {
        try {
            $this->total(10000, 'NOPE1234', new DiscountCode('TENOFF', 10));
            self::fail('Expected InvalidDiscountCode');
        } catch (InvalidDiscountCode $e) {
            self::assertSame('unknown', $e->reason);
        }
    }

    public function testAc5UnknownWithoutRepository(): void
    {
        $this->expectException(InvalidDiscountCode::class);
        (new OrderTotal())->calculate($this->cart(10000), 'TENOFF', $this->now);
    }

    public function testAc5ExpiredAtExactMoment(): void
    {
        $code = new DiscountCode('OLDCODE', 10, null, $this->now);
        self::assertTrue($code->isExpired($this->now));
        self::assertFalse($code->isExpired($this->now->modify('-1 second')));
        try {
            $this->total(10000, 'OLDCODE', $code);
            self::fail('Expected InvalidDiscountCode');
        } catch (InvalidDiscountCode $e) {
            self::assertSame('expired', $e->reason);
        }
    }

    public function testAc6NoCodeUnchanged(): void
    {
        $t = (new OrderTotal())->calculate($this->cart(5000));
        self::assertSame([5000, 1500, 6500, 0], [$t->subtotalCents, $t->shippingCents, $t->totalCents, $t->discountCents]);
        self::assertSame(0, (new TotalBreakdown(1, 2, 3))->discountCents);
    }

    /** @return iterable<string, array{string, int, ?int}> */
    public static function invalidCodes(): iterable
    {
        yield 'too short' => ['ABC', 10, null];
        yield 'too long' => ['ABCDEFGHIJKLMNOPQ', 10, null];
        yield 'symbol' => ['SAVE-10', 10, null];
        yield 'zero percent' => ['SAVE10', 0, null];
        yield 'over 100 percent' => ['SAVE10', 101, null];
        yield 'zero cap' => ['SAVE10', 10, 0];
    }

    /** @dataProvider invalidCodes */
    public function testAc7Validation(string $code, int $percent, ?int $cap): void
    {
        $this->expectException(\InvalidArgumentException::class);
        new DiscountCode($code, $percent, $cap);
    }
}
