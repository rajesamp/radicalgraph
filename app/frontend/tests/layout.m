// Local WebKit smoke test. Run against a disposable local server with seeded data.
#import <Cocoa/Cocoa.h>
#import <WebKit/WebKit.h>

@interface Check : NSObject <WKNavigationDelegate, WKScriptMessageHandler>
@property(strong) WKWebView *view;
@end
@implementation Check
- (void)webView:(WKWebView *)webView didFinishNavigation:(WKNavigation *)navigation {
    NSString *js = [NSString stringWithContentsOfFile:@"app/frontend/tests/layout.js"
                                             encoding:NSUTF8StringEncoding error:nil];
    [webView evaluateJavaScript:js completionHandler:^(id value, NSError *error) {
        if (error) { NSLog(@"%@",error); exit(1); }
    }];
}
- (void)userContentController:(WKUserContentController *)c didReceiveScriptMessage:(WKScriptMessage *)m {
    if ([m.body isKindOfClass:NSArray.class]) {
        [self.view setFrameSize:NSMakeSize([m.body[0] intValue], [m.body[1] intValue])];
        return;
    }
    NSLog(@"%@",m.body);
    if ([m.body isEqual:@"pass"]) exit(0);
    if ([m.body hasPrefix:@"FAIL"]) exit(1);
}
@end

int main(void) {
    @autoreleasepool {
        [NSApplication sharedApplication];
        Check *test = [Check new];
        WKWebViewConfiguration *config = [WKWebViewConfiguration new];
        config.websiteDataStore = WKWebsiteDataStore.nonPersistentDataStore;
        [config.userContentController addScriptMessageHandler:test name:@"test"];
        test.view = [[WKWebView alloc] initWithFrame:NSMakeRect(0,0,1024,662) configuration:config];
        test.view.navigationDelegate = test;
        [test.view loadRequest:[NSURLRequest requestWithURL:[NSURL URLWithString:@"http://127.0.0.1:8001/"]]];
        [[NSRunLoop mainRunLoop] runUntilDate:[NSDate dateWithTimeIntervalSinceNow:35]];
        NSLog(@"FAIL timeout");
        return 1;
    }
}
