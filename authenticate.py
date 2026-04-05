"""
Main Authentication Orchestrator
Runs LinkedIn and Indeed authentication flows sequentially.
"""

import asyncio
import logging
import sys
from pathlib import Path

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent))

from app.auth.linkedin_auth import LinkedInAuthenticator
from app.auth.indeed_auth import IndeedAuthenticator

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(Path(__file__).parent / "data" / "auth.log", encoding='utf-8')
    ]
)
logger = logging.getLogger(__name__)


async def authenticate_linkedin() -> bool:
    """
    Authenticate with LinkedIn.
    
    Returns:
        bool: True if authentication successful
    """
    logger.info("=" * 60)
    logger.info("LINKEDIN AUTHENTICATION")
    logger.info("=" * 60)
    
    authenticator = LinkedInAuthenticator()
    
    # Check for existing valid session
    if await authenticator.is_logged_in():
        logger.info("Found existing LinkedIn session. Verifying...")
        if await authenticator.load_session():
            logger.info("✓ Existing LinkedIn session is valid.")
            return True
        else:
            logger.info("Existing LinkedIn session expired. Please login again.")
    
    # Perform fresh login
    success = await authenticator.login()
    if success:
        logger.info("✓ LinkedIn authentication completed successfully!")
    else:
        logger.error("✗ LinkedIn authentication failed.")
    
    return success


async def authenticate_indeed() -> bool:
    """
    Authenticate with Indeed.
    
    Returns:
        bool: True if authentication successful
    """
    logger.info("=" * 60)
    logger.info("INDEED AUTHENTICATION")
    logger.info("=" * 60)
    
    authenticator = IndeedAuthenticator()
    
    # Check for existing valid session
    if await authenticator.is_logged_in():
        logger.info("Found existing Indeed session. Verifying...")
        if await authenticator.load_session():
            logger.info("✓ Existing Indeed session is valid.")
            return True
        else:
            logger.info("Existing Indeed session expired. Please login again.")
    
    # Perform fresh login
    success = await authenticator.login()
    if success:
        logger.info("✓ Indeed authentication completed successfully!")
    else:
        logger.error("✗ Indeed authentication failed.")
    
    return success


async def main():
    """Main orchestrator for all platform authentications."""
    logger.info("=" * 60)
    logger.info("AI JOB RECOMMENDATION SYSTEM - AUTHENTICATION")
    logger.info("=" * 60)
    logger.info("This script will guide you through logging into:")
    logger.info("  1. LinkedIn")
    logger.info("  2. Indeed")
    logger.info("")
    logger.info("For each platform:")
    logger.info("  - A browser window will open")
    logger.info("  - Complete the login process")
    logger.info("  - Close the tab after successful login")
    logger.info("  - Session data will be saved automatically")
    logger.info("=" * 60)
    logger.info("")
    
    # Track overall success
    results = {
        "LinkedIn": False,
        "Indeed": False
    }
    
    # Step 1: LinkedIn Authentication
    try:
        results["LinkedIn"] = await authenticate_linkedin()
        await asyncio.sleep(2)  # Brief pause between authentications
    except Exception as e:
        logger.error(f"LinkedIn authentication crashed: {e}")
        results["LinkedIn"] = False
    
    # Step 2: Indeed Authentication
    try:
        results["Indeed"] = await authenticate_indeed()
    except Exception as e:
        logger.error(f"Indeed authentication crashed: {e}")
        results["Indeed"] = False
    
    # Summary
    logger.info("")
    logger.info("=" * 60)
    logger.info("AUTHENTICATION SUMMARY")
    logger.info("=" * 60)
    
    for platform, success in results.items():
        status = "✓ SUCCESS" if success else "✗ FAILED"
        logger.info(f"{platform}: {status}")
    
    if all(results.values()):
        logger.info("")
        logger.info("All platforms authenticated successfully!")
        logger.info("Session data saved in: data/ directory")
        logger.info("You can now proceed to job scraping phase.")
        return 0
    else:
        logger.warning("")
        logger.warning("Some authentications failed. You can re-run this script.")
        logger.warning("Only failed platforms will prompt for login next time.")
        return 1


if __name__ == "__main__":
    try:
        exit_code = asyncio.run(main())
        sys.exit(exit_code)
    except KeyboardInterrupt:
        logger.warning("\nAuthentication interrupted by user.")
        sys.exit(1)
    except Exception as e:
        logger.error(f"Fatal error: {e}", exc_info=True)
        sys.exit(1)
