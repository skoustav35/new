"""
Payment Processing System - Stripe and Razorpay Integration
Handles webhooks, credit purchases, subscriptions, and payment verification
"""
import os
import json
import hashlib
import hmac
import asyncio
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any, Tuple
from fastapi import HTTPException, status
import stripe
import httpx
from pydantic import BaseModel, Field
from enum import Enum
import uuid
import logging

from credits import credit_manager, TransactionType, Tier
from auth import auth_manager

logger = logging.getLogger(__name__)

class PaymentProvider(str, Enum):
    STRIPE = "stripe"
    RAZORPAY = "razorpay"

class PaymentStatus(str, Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    REFUNDED = "refunded"
    CANCELLED = "cancelled"

class PaymentMethod(BaseModel):
    id: str
    provider: PaymentProvider
    type: str  # "card", "bank_account", etc.
    last4: str
    brand: Optional[str] = None
    expiry_month: Optional[int] = None
    expiry_year: Optional[int] = None
    is_default: bool = False

class Payment(BaseModel):
    id: str
    user_id: str
    provider: PaymentProvider
    amount: float
    currency: str = "usd"
    status: PaymentStatus
    description: str
    metadata: Dict[str, Any]
    provider_payment_id: str
    created_at: datetime
    updated_at: datetime
    completed_at: Optional[datetime] = None
    failure_reason: Optional[str] = None
    refund_amount: float = 0.0

class Subscription(BaseModel):
    id: str
    user_id: str
    provider: PaymentProvider
    plan_id: str
    status: str  # "active", "cancelled", "past_due", "unpaid"
    current_period_start: datetime
    current_period_end: datetime
    cancel_at_period_end: bool = False
    provider_subscription_id: str
    created_at: datetime
    updated_at: datetime
    cancelled_at: Optional[datetime] = None

class WebhookEvent(BaseModel):
    id: str
    provider: PaymentProvider
    type: str
    data: Dict[str, Any]
    processed: bool = False
    created_at: datetime
    processed_at: Optional[datetime] = None
    error_message: Optional[str] = None

class PaymentProcessor:
    def __init__(self):
        # Initialize Stripe
        stripe.api_key = os.getenv("STRIPE_SECRET_KEY")
        stripe.webhook_secret = os.getenv("STRIPE_WEBHOOK_SECRET")
        
        # Razorpay configuration
        self.razorpay_key_id = os.getenv("RAZORPAY_KEY_ID")
        self.razorpay_key_secret = os.getenv("RAZORPAY_KEY_SECRET")
        self.razorpay_webhook_secret = os.getenv("RAZORPAY_WEBHOOK_SECRET")
        
        # In-memory storage (replace with database in production)
        self.payments_db: Dict[str, Payment] = {}
        self.subscriptions_db: Dict[str, Subscription] = {}
        self.webhook_events_db: Dict[str, WebhookEvent] = {}
        self.payment_methods_db: Dict[str, List[PaymentMethod]] = {}
        
        # Credit package mappings
        self.stripe_price_mapping = {
            "starter": "price_starter_pack",
            "pro": "price_pro_pack", 
            "enterprise": "price_enterprise_pack",
            "mega": "price_mega_pack"
        }
        
        self.razorpay_plan_mapping = {
            "starter": "plan_starter_pack",
            "pro": "plan_pro_pack",
            "enterprise": "plan_enterprise_pack", 
            "mega": "plan_mega_pack"
        }

    async def create_payment_intent(self, user_id: str, package_id: str, provider: PaymentProvider) -> Dict[str, Any]:
        """Create payment intent for credit package purchase"""
        package = credit_manager.get_package_by_id(package_id)
        if not package:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Package not found"
            )
        
        if provider == PaymentProvider.STRIPE:
            return await self._create_stripe_payment_intent(user_id, package)
        elif provider == PaymentProvider.RAZORPAY:
            return await self._create_razorpay_order(user_id, package)
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Unsupported payment provider"
            )

    async def _create_stripe_payment_intent(self, user_id: str, package) -> Dict[str, Any]:
        """Create Stripe payment intent"""
        try:
            # Convert to cents for Stripe
            amount_cents = int(package.price_usd * 100)
            
            intent = stripe.PaymentIntent.create(
                amount=amount_cents,
                currency="usd",
                metadata={
                    "user_id": user_id,
                    "package_id": package.id,
                    "package_name": package.name,
                    "credits": str(package.credits),
                    "bonus_credits": str(package.bonus_credits)
                },
                automatic_payment_methods={"enabled": True}
            )
            
            # Store payment record
            payment = Payment(
                id=str(uuid.uuid4()),
                user_id=user_id,
                provider=PaymentProvider.STRIPE,
                amount=package.price_usd,
                status=PaymentStatus.PENDING,
                description=f"Purchase of {package.name}",
                metadata={
                    "package_id": package.id,
                    "credits": package.credits,
                    "bonus_credits": package.bonus_credits
                },
                provider_payment_id=intent.id,
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow()
            )
            
            self.payments_db[payment.id] = payment
            
            return {
                "payment_id": payment.id,
                "client_secret": intent.client_secret,
                "amount": package.price_usd,
                "currency": "usd",
                "package": {
                    "id": package.id,
                    "name": package.name,
                    "credits": package.credits,
                    "bonus_credits": package.bonus_credits
                }
            }
            
        except stripe.error.StripeError as e:
            logger.error(f"Stripe error: {e}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Payment processing error: {str(e)}"
            )

    async def _create_razorpay_order(self, user_id: str, package) -> Dict[str, Any]:
        """Create Razorpay order"""
        try:
            # Razorpay uses amount in paise (multiply by 100)
            amount_paise = int(package.price_usd * 100 * 83)  # Approximate USD to INR conversion
            
            order_data = {
                "amount": amount_paise,
                "currency": "INR",
                "receipt": f"receipt_{uuid.uuid4().hex[:8]}",
                "notes": {
                    "user_id": user_id,
                    "package_id": package.id,
                    "package_name": package.name,
                    "credits": str(package.credits),
                    "bonus_credits": str(package.bonus_credits)
                }
            }
            
            # Create Razorpay order
            async with httpx.AsyncClient() as client:
                auth = (self.razorpay_key_id, self.razorpay_key_secret)
                response = await client.post(
                    "https://api.razorpay.com/v1/orders",
                    json=order_data,
                    auth=auth
                )
                
                if response.status_code != 200:
                    raise HTTPException(
                        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                        detail="Failed to create Razorpay order"
                    )
                
                order = response.json()
            
            # Store payment record
            payment = Payment(
                id=str(uuid.uuid4()),
                user_id=user_id,
                provider=PaymentProvider.RAZORPAY,
                amount=package.price_usd,
                status=PaymentStatus.PENDING,
                description=f"Purchase of {package.name}",
                metadata={
                    "package_id": package.id,
                    "credits": package.credits,
                    "bonus_credits": package.bonus_credits,
                    "razorpay_order_id": order["id"]
                },
                provider_payment_id=order["id"],
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow()
            )
            
            self.payments_db[payment.id] = payment
            
            return {
                "payment_id": payment.id,
                "order_id": order["id"],
                "amount": package.price_usd,
                "currency": "USD",
                "amount_inr": amount_paise / 100,
                "package": {
                    "id": package.id,
                    "name": package.name,
                    "credits": package.credits,
                    "bonus_credits": package.bonus_credits
                }
            }
            
        except Exception as e:
            logger.error(f"Razorpay error: {e}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Payment processing error: {str(e)}"
            )

    async def create_subscription(self, user_id: str, plan_id: str, provider: PaymentProvider) -> Dict[str, Any]:
        """Create subscription for a plan"""
        plan = credit_manager.get_plan_by_id(plan_id)
        if not plan:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Plan not found"
            )
        
        if provider == PaymentProvider.STRIPE:
            return await self._create_stripe_subscription(user_id, plan)
        elif provider == PaymentProvider.RAZORPAY:
            return await self._create_razorpay_subscription(user_id, plan)
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Unsupported payment provider"
            )

    async def _create_stripe_subscription(self, user_id: str, plan) -> Dict[str, Any]:
        """Create Stripe subscription"""
        try:
            # Create or get customer
            customer = await self._get_or_create_stripe_customer(user_id)
            
            subscription = stripe.Subscription.create(
                customer=customer.id,
                items=[{"price": plan.stripe_price_id}],
                metadata={
                    "user_id": user_id,
                    "plan_id": plan.id,
                    "plan_name": plan.name
                },
                payment_behavior="default_incomplete",
                payment_settings={"save_default_payment_method": "on_subscription"},
                expand=["latest_invoice.payment_intent"]
            )
            
            # Store subscription record
            subscription_record = Subscription(
                id=str(uuid.uuid4()),
                user_id=user_id,
                provider=PaymentProvider.STRIPE,
                plan_id=plan.id,
                status=subscription.status,
                current_period_start=datetime.fromtimestamp(subscription.current_period_start),
                current_period_end=datetime.fromtimestamp(subscription.current_period_end),
                provider_subscription_id=subscription.id,
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow()
            )
            
            self.subscriptions_db[subscription_record.id] = subscription_record
            
            return {
                "subscription_id": subscription_record.id,
                "client_secret": subscription.latest_invoice.payment_intent.client_secret,
                "plan": {
                    "id": plan.id,
                    "name": plan.name,
                    "price": plan.price_usd,
                    "billing_cycle": plan.billing_cycle
                }
            }
            
        except stripe.error.StripeError as e:
            logger.error(f"Stripe subscription error: {e}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Subscription creation error: {str(e)}"
            )

    async def _create_razorpay_subscription(self, user_id: str, plan) -> Dict[str, Any]:
        """Create Razorpay subscription"""
        try:
            # Razorpay subscription creation
            subscription_data = {
                "plan_id": plan.razorpay_plan_id,
                "customer_notify": 1,
                "quantity": 1,
                "total_count": 12,  # 12 months for yearly, can be adjusted
                "notes": {
                    "user_id": user_id,
                    "plan_id": plan.id,
                    "plan_name": plan.name
                }
            }
            
            async with httpx.AsyncClient() as client:
                auth = (self.razorpay_key_id, self.razorpay_key_secret)
                response = await client.post(
                    "https://api.razorpay.com/v1/subscriptions",
                    json=subscription_data,
                    auth=auth
                )
                
                if response.status_code != 200:
                    raise HTTPException(
                        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                        detail="Failed to create Razorpay subscription"
                    )
                
                subscription = response.json()
            
            # Store subscription record
            subscription_record = Subscription(
                id=str(uuid.uuid4()),
                user_id=user_id,
                provider=PaymentProvider.RAZORPAY,
                plan_id=plan.id,
                status="created",
                current_period_start=datetime.utcnow(),
                current_period_end=datetime.utcnow() + timedelta(days=30),
                provider_subscription_id=subscription["id"],
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow()
            )
            
            self.subscriptions_db[subscription_record.id] = subscription_record
            
            return {
                "subscription_id": subscription_record.id,
                "razorpay_subscription_id": subscription["id"],
                "plan": {
                    "id": plan.id,
                    "name": plan.name,
                    "price": plan.price_usd,
                    "billing_cycle": plan.billing_cycle
                }
            }
            
        except Exception as e:
            logger.error(f"Razorpay subscription error: {e}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Subscription creation error: {str(e)}"
            )

    async def _get_or_create_stripe_customer(self, user_id: str):
        """Get or create Stripe customer"""
        user = auth_manager.get_user_by_id(user_id)
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )
        
        # Check if customer already exists
        customers = stripe.Customer.list(email=user.email, limit=1)
        
        if customers.data:
            return customers.data[0]
        
        # Create new customer
        customer = stripe.Customer.create(
            email=user.email,
            name=user.name,
            metadata={"user_id": user_id}
        )
        
        return customer

    async def process_stripe_webhook(self, payload: bytes, signature: str) -> Dict[str, Any]:
        """Process Stripe webhook"""
        try:
            event = stripe.Webhook.construct_event(
                payload, signature, stripe.webhook_secret
            )
        except ValueError as e:
            logger.error(f"Invalid webhook payload: {e}")
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid webhook payload"
            )
        except stripe.error.SignatureVerificationError as e:
            logger.error(f"Invalid webhook signature: {e}")
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid webhook signature"
            )
        
        # Store webhook event
        webhook_event = WebhookEvent(
            id=str(uuid.uuid4()),
            provider=PaymentProvider.STRIPE,
            type=event.type,
            data=event.to_dict(),
            created_at=datetime.utcnow()
        )
        
        try:
            result = await self._process_stripe_event(event)
            webhook_event.processed = True
            webhook_event.processed_at = datetime.utcnow()
            
        except Exception as e:
            webhook_event.error_message = str(e)
            logger.error(f"Error processing webhook: {e}")
            result = {"error": str(e)}
        
        self.webhook_events_db[webhook_event.id] = webhook_event
        
        return result

    async def _process_stripe_event(self, event) -> Dict[str, Any]:
        """Process specific Stripe event"""
        event_type = event.type
        
        if event_type == "payment_intent.succeeded":
            return await self._handle_stripe_payment_success(event.data.object)
        elif event_type == "payment_intent.payment_failed":
            return await self._handle_stripe_payment_failure(event.data.object)
        elif event_type == "invoice.payment_succeeded":
            return await self._handle_stripe_invoice_payment_success(event.data.object)
        elif event_type == "customer.subscription.created":
            return await self._handle_stripe_subscription_created(event.data.object)
        elif event_type == "customer.subscription.deleted":
            return await self._handle_stripe_subscription_deleted(event.data.object)
        else:
            logger.info(f"Unhandled Stripe event type: {event_type}")
            return {"status": "ignored", "event_type": event_type}

    async def _handle_stripe_payment_success(self, payment_intent):
        """Handle successful Stripe payment"""
        user_id = payment_intent.metadata.get("user_id")
        package_id = payment_intent.metadata.get("package_id")
        
        if not user_id or not package_id:
            logger.error("Missing user_id or package_id in payment intent metadata")
            return {"error": "Missing metadata"}
        
        # Find payment record
        payment_record = None
        for payment in self.payments_db.values():
            if payment.provider_payment_id == payment_intent.id and payment.user_id == user_id:
                payment_record = payment
                break
        
        if not payment_record:
            logger.error(f"Payment record not found for Stripe payment intent: {payment_intent.id}")
            return {"error": "Payment record not found"}
        
        # Update payment status
        payment_record.status = PaymentStatus.COMPLETED
        payment_record.completed_at = datetime.utcnow()
        payment_record.updated_at = datetime.utcnow()
        
        # Process credit purchase
        try:
            transaction = credit_manager.purchase_credits(
                user_id=user_id,
                package_id=package_id,
                payment_id=payment_intent.id,
                payment_method="stripe"
            )
            
            return {
                "status": "success",
                "payment_id": payment_record.id,
                "transaction_id": transaction.id,
                "credits_added": transaction.amount
            }
            
        except Exception as e:
            logger.error(f"Error processing credit purchase: {e}")
            return {"error": f"Credit processing error: {str(e)}"}

    async def _handle_stripe_payment_failure(self, payment_intent):
        """Handle failed Stripe payment"""
        user_id = payment_intent.metadata.get("user_id")
        
        # Find and update payment record
        payment_record = None
        for payment in self.payments_db.values():
            if payment.provider_payment_id == payment_intent.id and payment.user_id == user_id:
                payment_record = payment
                break
        
        if payment_record:
            payment_record.status = PaymentStatus.FAILED
            payment_record.failure_reason = payment_intent.last_payment_error.message if payment_intent.last_payment_error else "Payment failed"
            payment_record.updated_at = datetime.utcnow()
        
        return {"status": "payment_failed", "payment_id": payment_record.id if payment_record else None}

    async def _handle_stripe_invoice_payment_success(self, invoice):
        """Handle successful Stripe invoice payment (subscription renewal)"""
        subscription_id = invoice.subscription
        
        # Find subscription record
        subscription_record = None
        for sub in self.subscriptions_db.values():
            if sub.provider_subscription_id == subscription_id:
                subscription_record = sub
                break
        
        if not subscription_record:
            logger.error(f"Subscription record not found: {subscription_id}")
            return {"error": "Subscription not found"}
        
        # Update subscription period
        subscription_record.current_period_start = datetime.fromtimestamp(invoice.period_start)
        subscription_record.current_period_end = datetime.fromtimestamp(invoice.period_end)
        subscription_record.updated_at = datetime.utcnow()
        
        # Add monthly credits
        plan = credit_manager.get_plan_by_id(subscription_record.plan_id)
        if plan:
            transaction = credit_manager.credit_user(
                user_id=subscription_record.user_id,
                amount=plan.credits_per_month,
                description=f"Monthly credits - {plan.name}",
                transaction_type=TransactionType.SUBSCRIPTION,
                metadata={"subscription_id": subscription_record.id, "plan_id": plan.id}
            )
            
            return {
                "status": "success",
                "subscription_id": subscription_record.id,
                "transaction_id": transaction.id,
                "credits_added": transaction.amount
            }
        
        return {"error": "Plan not found"}

    async def _handle_stripe_subscription_created(self, subscription):
        """Handle Stripe subscription creation"""
        user_id = subscription.metadata.get("user_id")
        plan_id = subscription.metadata.get("plan_id")
        
        # Find subscription record
        subscription_record = None
        for sub in self.subscriptions_db.values():
            if sub.provider_subscription_id == subscription.id:
                subscription_record = sub
                break
        
        if subscription_record:
            subscription_record.status = subscription.status
            subscription_record.current_period_start = datetime.fromtimestamp(subscription.current_period_start)
            subscription_record.current_period_end = datetime.fromtimestamp(subscription.current_period_end)
            subscription_record.updated_at = datetime.utcnow()
        
        return {"status": "subscription_created", "subscription_id": subscription_record.id if subscription_record else None}

    async def _handle_stripe_subscription_deleted(self, subscription):
        """Handle Stripe subscription deletion/cancellation"""
        # Find subscription record
        subscription_record = None
        for sub in self.subscriptions_db.values():
            if sub.provider_subscription_id == subscription.id:
                subscription_record = sub
                break
        
        if subscription_record:
            subscription_record.status = "cancelled"
            subscription_record.cancelled_at = datetime.utcnow()
            subscription_record.updated_at = datetime.utcnow()
        
        return {"status": "subscription_cancelled", "subscription_id": subscription_record.id if subscription_record else None}

    async def process_razorpay_webhook(self, payload: bytes, signature: str) -> Dict[str, Any]:
        """Process Razorpay webhook"""
        try:
            # Verify webhook signature
            expected_signature = hmac.new(
                self.razorpay_webhook_secret.encode(),
                payload,
                hashlib.sha256
            ).hexdigest()
            
            if not hmac.compare_digest(expected_signature, signature):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Invalid webhook signature"
                )
        
        except Exception as e:
            logger.error(f"Razorpay webhook verification error: {e}")
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Webhook verification failed"
            )
        
        # Parse webhook body
        try:
            webhook_data = json.loads(payload.decode())
        except json.JSONDecodeError as e:
            logger.error(f"Invalid webhook JSON: {e}")
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid webhook JSON"
            )
        
        # Store webhook event
        webhook_event = WebhookEvent(
            id=str(uuid.uuid4()),
            provider=PaymentProvider.RAZORPAY,
            type=webhook_data.get("event"),
            data=webhook_data,
            created_at=datetime.utcnow()
        )
        
        try:
            result = await self._process_razorpay_event(webhook_data)
            webhook_event.processed = True
            webhook_event.processed_at = datetime.utcnow()
            
        except Exception as e:
            webhook_event.error_message = str(e)
            logger.error(f"Error processing Razorpay webhook: {e}")
            result = {"error": str(e)}
        
        self.webhook_events_db[webhook_event.id] = webhook_event
        
        return result

    async def _process_razorpay_event(self, webhook_data: Dict[str, Any]) -> Dict[str, Any]:
        """Process specific Razorpay event"""
        event_type = webhook_data.get("event")
        
        if event_type == "payment.captured":
            return await self._handle_razorpay_payment_captured(webhook_data)
        elif event_type == "payment.failed":
            return await self._handle_razorpay_payment_failed(webhook_data)
        elif event_type == "subscription.authenticated":
            return await self._handle_razorpay_subscription_authenticated(webhook_data)
        else:
            logger.info(f"Unhandled Razorpay event type: {event_type}")
            return {"status": "ignored", "event_type": event_type}

    async def _handle_razorpay_payment_captured(self, webhook_data: Dict[str, Any]) -> Dict[str, Any]:
        """Handle successful Razorpay payment"""
        payment_entity = webhook_data.get("payload", {}).get("payment", {}).get("entity", {})
        
        notes = payment_entity.get("notes", {})
        user_id = notes.get("user_id")
        package_id = notes.get("package_id")
        
        if not user_id or not package_id:
            logger.error("Missing user_id or package_id in Razorpay payment notes")
            return {"error": "Missing metadata"}
        
        # Find payment record
        payment_record = None
        for payment in self.payments_db.values():
            if payment.provider_payment_id == payment_entity.get("order_id") and payment.user_id == user_id:
                payment_record = payment
                break
        
        if not payment_record:
            logger.error(f"Payment record not found for Razorpay order: {payment_entity.get('order_id')}")
            return {"error": "Payment record not found"}
        
        # Update payment status
        payment_record.status = PaymentStatus.COMPLETED
        payment_record.completed_at = datetime.utcnow()
        payment_record.updated_at = datetime.utcnow()
        
        # Process credit purchase
        try:
            transaction = credit_manager.purchase_credits(
                user_id=user_id,
                package_id=package_id,
                payment_id=payment_entity.get("id"),
                payment_method="razorpay"
            )
            
            return {
                "status": "success",
                "payment_id": payment_record.id,
                "transaction_id": transaction.id,
                "credits_added": transaction.amount
            }
            
        except Exception as e:
            logger.error(f"Error processing credit purchase: {e}")
            return {"error": f"Credit processing error: {str(e)}"}

    async def _handle_razorpay_payment_failed(self, webhook_data: Dict[str, Any]) -> Dict[str, Any]:
        """Handle failed Razorpay payment"""
        payment_entity = webhook_data.get("payload", {}).get("payment", {}).get("entity", {})
        
        notes = payment_entity.get("notes", {})
        user_id = notes.get("user_id")
        
        # Find and update payment record
        payment_record = None
        for payment in self.payments_db.values():
            if payment.provider_payment_id == payment_entity.get("order_id") and payment.user_id == user_id:
                payment_record = payment
                break
        
        if payment_record:
            payment_record.status = PaymentStatus.FAILED
            payment_record.failure_reason = payment_entity.get("error_description", "Payment failed")
            payment_record.updated_at = datetime.utcnow()
        
        return {"status": "payment_failed", "payment_id": payment_record.id if payment_record else None}

    async def _handle_razorpay_subscription_authenticated(self, webhook_data: Dict[str, Any]) -> Dict[str, Any]:
        """Handle Razorpay subscription authentication"""
        subscription_entity = webhook_data.get("payload", {}).get("subscription", {}).get("entity", {})
        
        notes = subscription_entity.get("notes", {})
        user_id = notes.get("user_id")
        plan_id = notes.get("plan_id")
        
        # Find subscription record
        subscription_record = None
        for sub in self.subscriptions_db.values():
            if sub.provider_subscription_id == subscription_entity.get("id"):
                subscription_record = sub
                break
        
        if subscription_record:
            subscription_record.status = subscription_entity.get("status")
            subscription_record.current_period_start = datetime.fromtimestamp(subscription_entity.get("current_start"))
            subscription_record.current_period_end = datetime.fromtimestamp(subscription_entity.get("current_end"))
            subscription_record.updated_at = datetime.utcnow()
        
        return {"status": "subscription_authenticated", "subscription_id": subscription_record.id if subscription_record else None}

    def get_user_payments(self, user_id: str, limit: int = 50, offset: int = 0) -> List[Payment]:
        """Get user's payment history"""
        user_payments = [p for p in self.payments_db.values() if p.user_id == user_id]
        
        # Sort by created_at (newest first)
        user_payments.sort(key=lambda p: p.created_at, reverse=True)
        
        # Apply pagination
        return user_payments[offset:offset + limit]

    def get_user_subscriptions(self, user_id: str) -> List[Subscription]:
        """Get user's subscriptions"""
        return [s for s in self.subscriptions_db.values() if s.user_id == user_id]

    def cancel_subscription(self, subscription_id: str, user_id: str) -> bool:
        """Cancel user subscription"""
        subscription = self.subscriptions_db.get(subscription_id)
        if not subscription or subscription.user_id != user_id:
            return False
        
        try:
            if subscription.provider == PaymentProvider.STRIPE:
                stripe.Subscription.delete(subscription.provider_subscription_id)
            elif subscription.provider == PaymentProvider.RAZORPAY:
                # Razorpay subscription cancellation
                pass  # Implement Razorpay cancellation
            
            subscription.cancel_at_period_end = True
            subscription.updated_at = datetime.utcnow()
            
            return True
            
        except Exception as e:
            logger.error(f"Error cancelling subscription: {e}")
            return False

    def get_payment_stats(self) -> Dict[str, Any]:
        """Get payment system statistics"""
        total_payments = len(self.payments_db)
        total_subscriptions = len(self.subscriptions_db)
        
        completed_payments = len([p for p in self.payments_db.values() if p.status == PaymentStatus.COMPLETED])
        failed_payments = len([p for p in self.payments_db.values() if p.status == PaymentStatus.FAILED])
        
        total_revenue = sum(p.amount for p in self.payments_db.values() if p.status == PaymentStatus.COMPLETED)
        
        active_subscriptions = len([s for s in self.subscriptions_db.values() if s.status == "active"])
        
        return {
            "total_payments": total_payments,
            "completed_payments": completed_payments,
            "failed_payments": failed_payments,
            "total_subscriptions": total_subscriptions,
            "active_subscriptions": active_subscriptions,
            "total_revenue": total_revenue,
            "success_rate": completed_payments / total_payments if total_payments > 0 else 0
        }

# Global payment processor instance
payment_processor = PaymentProcessor()
