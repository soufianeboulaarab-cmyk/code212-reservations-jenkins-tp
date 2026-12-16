import hudson.security.FullControlOnceLoggedInAuthorizationStrategy
import hudson.security.HudsonPrivateSecurityRealm
import jenkins.model.Jenkins
import jenkins.model.JenkinsLocationConfiguration

def jenkins = Jenkins.get()
if (jenkins.getSecurityRealm() == hudson.security.SecurityRealm.NO_AUTHENTICATION) {
    def realm = new HudsonPrivateSecurityRealm(false)
    realm.createAccount('tp', System.getenv('LAB_PASSWORD'))
    jenkins.setSecurityRealm(realm)

    def strategy = new FullControlOnceLoggedInAuthorizationStrategy()
    strategy.setAllowAnonymousRead(false)
    jenkins.setAuthorizationStrategy(strategy)
    jenkins.setNumExecutors(4)
    jenkins.save()
}

def location = JenkinsLocationConfiguration.get()
if (!location.getUrl()) {
    location.setUrl(System.getenv('JENKINS_PUBLIC_URL'))
    location.save()
}
