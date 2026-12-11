#import <UIKit/UIKit.h>
#import <Foundation/Foundation.h>

static NSString * const XYConfigURL = @"https://xiaoyun1995314.github.io/my-source/popup.json";
static NSString * const XYLastShownKey = @"com.xinyun.popup.lastClosedAt";
static NSString * const XYShownOnceKey = @"com.xinyun.popup.shownOnce";
static BOOL XYRequestInFlight = NO;
static BOOL XYPopupPresented = NO;

static NSString *XYString(id value, NSString *fallback) {
    if (![value isKindOfClass:NSString.class]) return fallback ?: @"";
    NSString *s = [(NSString *)value stringByTrimmingCharactersInSet:NSCharacterSet.whitespaceAndNewlineCharacterSet];
    return s.length ? s : (fallback ?: @"");
}
static UIViewController *XYTopController(void) {
    UIApplication *app = UIApplication.sharedApplication;
    UIWindow *keyWindow = nil;
    if (@available(iOS 13.0, *)) {
        for (UIScene *scene in app.connectedScenes) {
            if (scene.activationState != UISceneActivationStateForegroundActive || ![scene isKindOfClass:UIWindowScene.class]) continue;
            for (UIWindow *window in ((UIWindowScene *)scene).windows) if (window.isKeyWindow) { keyWindow = window; break; }
            if (keyWindow) break;
        }
    }
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wdeprecated-declarations"
    if (!keyWindow) keyWindow = app.keyWindow;
#pragma clang diagnostic pop
    UIViewController *vc = keyWindow.rootViewController;
    while (vc) {
        if (vc.presentedViewController) vc = vc.presentedViewController;
        else if ([vc isKindOfClass:UINavigationController.class]) vc = ((UINavigationController *)vc).visibleViewController;
        else if ([vc isKindOfClass:UITabBarController.class]) vc = ((UITabBarController *)vc).selectedViewController;
        else break;
    }
    return vc;
}
@interface XYPassthroughView : UIView
@property(nonatomic, weak) UIView *popupCard;
@end
@implementation XYPassthroughView
- (BOOL)pointInside:(CGPoint)point withEvent:(UIEvent *)event {
    if (!self.popupCard) return NO;
    CGRect cardRect = [self convertRect:self.popupCard.bounds fromView:self.popupCard];
    return CGRectContainsPoint(cardRect, point);
}
@end

@interface XYPopupController : UIViewController
@property(nonatomic, copy) NSString *headingText, *bodyText, *primaryText, *secondaryText, *primaryURL, *imageURL, *popupTag, *brandTitle, *brandSubtitle, *displayMode;
@property(nonatomic, assign) NSInteger intervalDays;
@property(nonatomic, copy) NSArray<NSString *> *highlights;
@end
@implementation XYPopupController
- (void)loadView {
    self.view = [[XYPassthroughView alloc] initWithFrame:UIScreen.mainScreen.bounds];
}
- (void)viewDidLoad {
    [super viewDidLoad];
    self.modalPresentationStyle = UIModalPresentationOverFullScreen;
    self.view.backgroundColor = UIColor.clearColor; self.view.opaque = NO;
    UIScrollView *scroll = [UIScrollView new]; scroll.translatesAutoresizingMaskIntoConstraints = NO; scroll.backgroundColor = UIColor.clearColor; scroll.opaque = NO; scroll.alwaysBounceVertical = YES; [self.view addSubview:scroll];
    [NSLayoutConstraint activateConstraints:@[[scroll.topAnchor constraintEqualToAnchor:self.view.topAnchor],[scroll.bottomAnchor constraintEqualToAnchor:self.view.safeAreaLayoutGuide.bottomAnchor],[scroll.leadingAnchor constraintEqualToAnchor:self.view.leadingAnchor],[scroll.trailingAnchor constraintEqualToAnchor:self.view.trailingAnchor],[scroll.contentLayoutGuide.heightAnchor constraintGreaterThanOrEqualToAnchor:scroll.frameLayoutGuide.heightAnchor]]];
    UIView *card = [UIView new]; card.translatesAutoresizingMaskIntoConstraints = NO; card.backgroundColor = UIColor.whiteColor; card.layer.cornerRadius = 20; card.layer.borderWidth = 1; card.layer.borderColor = [UIColor colorWithWhite:0.92 alpha:1].CGColor; card.clipsToBounds = YES; [scroll addSubview:card]; ((XYPassthroughView *)self.view).popupCard = card;
    [NSLayoutConstraint activateConstraints:@[[card.topAnchor constraintGreaterThanOrEqualToAnchor:scroll.contentLayoutGuide.topAnchor constant:12],[card.bottomAnchor constraintEqualToAnchor:scroll.contentLayoutGuide.bottomAnchor constant:-8],[card.centerXAnchor constraintEqualToAnchor:scroll.frameLayoutGuide.centerXAnchor],[card.widthAnchor constraintEqualToAnchor:scroll.frameLayoutGuide.widthAnchor constant:-28],[card.widthAnchor constraintLessThanOrEqualToConstant:440]]];
    UIStackView *stack = [UIStackView new]; stack.axis = UILayoutConstraintAxisVertical; stack.spacing = 13; stack.translatesAutoresizingMaskIntoConstraints = NO; [card addSubview:stack];
    [NSLayoutConstraint activateConstraints:@[[stack.topAnchor constraintEqualToAnchor:card.topAnchor constant:24],[stack.leadingAnchor constraintEqualToAnchor:card.leadingAnchor constant:20],[stack.trailingAnchor constraintEqualToAnchor:card.trailingAnchor constant:-20],[stack.bottomAnchor constraintEqualToAnchor:card.bottomAnchor constant:-20]]];
    UILabel *(^makeLabel)(NSString *, CGFloat, UIFontWeight, NSTextAlignment) = ^UILabel *(NSString *text, CGFloat size, UIFontWeight weight, NSTextAlignment align) {
        UILabel *label = [UILabel new]; label.text = text; label.textColor = [UIColor colorWithRed:0.08 green:0.12 blue:0.22 alpha:1]; label.font = [UIFont systemFontOfSize:size weight:weight]; label.textAlignment = align; label.numberOfLines = 0; return label;
    };
    UIView *brandHeader = [UIView new]; brandHeader.translatesAutoresizingMaskIntoConstraints = NO; brandHeader.backgroundColor = [UIColor colorWithRed:0.88 green:0.94 blue:1 alpha:1]; brandHeader.layer.cornerRadius = 16; brandHeader.clipsToBounds = YES;
    UIImage *brandImage = [UIImage imageWithContentsOfFile:@"/Library/Application Support/XYPopup/logo.jpg"];
    UIImageView *brandLogo = [UIImageView new]; brandLogo.translatesAutoresizingMaskIntoConstraints = NO; brandLogo.contentMode = UIViewContentModeScaleAspectFill; brandLogo.image = brandImage; brandLogo.layer.cornerRadius = 14; brandLogo.clipsToBounds = YES; [brandHeader addSubview:brandLogo];
    if (self.imageURL.length) {
        NSURL *logoURL = [NSURL URLWithString:self.imageURL]; NSString *logoScheme = logoURL.scheme.lowercaseString;
        if (logoURL && ([logoScheme isEqualToString:@"https"] || [logoScheme isEqualToString:@"http"])) {
            [[[NSURLSession sharedSession] dataTaskWithURL:logoURL completionHandler:^(NSData *data, NSURLResponse *response, NSError *error) { if (!data.length || error) return; UIImage *remoteLogo = [UIImage imageWithData:data]; if (!remoteLogo) return; dispatch_async(dispatch_get_main_queue(), ^{ brandLogo.image = remoteLogo; }); }] resume];
        }
    }
    UIStackView *brandTexts = [UIStackView new]; brandTexts.axis = UILayoutConstraintAxisHorizontal; brandTexts.alignment = UIStackViewAlignmentCenter; brandTexts.spacing = 12; brandTexts.translatesAutoresizingMaskIntoConstraints = NO; [brandHeader addSubview:brandTexts];
    UILabel *brand = makeLabel(XYString(self.brandTitle,@"訫云资源"),17,UIFontWeightBold,NSTextAlignmentLeft); brand.textColor = [UIColor colorWithRed:0.02 green:0.36 blue:0.82 alpha:1];
    UILabel *brandSub = makeLabel(XYString(self.brandSubtitle,@"系统公告"),17,UIFontWeightBold,NSTextAlignmentLeft); brandSub.textColor = [UIColor colorWithRed:0.20 green:0.32 blue:0.52 alpha:1];
    [brandTexts addArrangedSubview:brand]; [brandTexts addArrangedSubview:brandSub];
    [NSLayoutConstraint activateConstraints:@[[brandHeader.heightAnchor constraintGreaterThanOrEqualToConstant:86],[brandLogo.leadingAnchor constraintEqualToAnchor:brandHeader.leadingAnchor constant:12],[brandLogo.centerYAnchor constraintEqualToAnchor:brandHeader.centerYAnchor],[brandLogo.widthAnchor constraintEqualToConstant:68],[brandLogo.heightAnchor constraintEqualToConstant:68],[brandTexts.trailingAnchor constraintEqualToAnchor:brandHeader.trailingAnchor constant:-12],[brandTexts.leadingAnchor constraintEqualToAnchor:brandLogo.trailingAnchor constant:12],[brandTexts.centerYAnchor constraintEqualToAnchor:brandHeader.centerYAnchor]]];
    [stack addArrangedSubview:brandHeader];
    UILabel *tag = makeLabel(self.popupTag ?: @"最新消息",13,UIFontWeightBold,NSTextAlignmentCenter); tag.backgroundColor = [UIColor colorWithRed:1 green:0.60 blue:0.08 alpha:1]; tag.layer.cornerRadius = 13; tag.clipsToBounds = YES; [stack addArrangedSubview:tag];
    UILabel *heading = makeLabel(self.headingText ?: @"訫云科技公告",23,UIFontWeightBold,NSTextAlignmentLeft); heading.textColor = [UIColor colorWithRed:0.06 green:0.10 blue:0.20 alpha:1]; [stack addArrangedSubview:heading];
    if (self.highlights.count) { NSMutableArray *valid = [NSMutableArray array]; for (id item in self.highlights) if ([item isKindOfClass:NSString.class] && [item length]) [valid addObject:item]; if (valid.count) { UILabel *points = makeLabel([valid componentsJoinedByString:@"   ·   "],12,UIFontWeightSemibold,NSTextAlignmentCenter); points.textColor = [UIColor colorWithRed:0.20 green:0.28 blue:0.42 alpha:1]; [stack addArrangedSubview:points]; } }
    UILabel *body = makeLabel(self.bodyText ?: @"",16,UIFontWeightRegular,NSTextAlignmentLeft); body.textColor = [UIColor colorWithRed:0.10 green:0.14 blue:0.22 alpha:1]; [stack addArrangedSubview:body];
    UIButton *(^makeButton)(NSString *, BOOL) = ^UIButton *(NSString *text, BOOL primary) { UIButton *button = [UIButton buttonWithType:UIButtonTypeSystem]; [button setTitle:text forState:UIControlStateNormal]; [button setTitleColor:UIColor.whiteColor forState:UIControlStateNormal]; button.titleLabel.font = [UIFont systemFontOfSize:16 weight:UIFontWeightBold]; button.backgroundColor = primary ? [UIColor colorWithRed:0.02 green:0.48 blue:0.96 alpha:1] : [UIColor colorWithWhite:1 alpha:0.15]; button.layer.cornerRadius = 20; button.contentEdgeInsets = UIEdgeInsetsMake(12,14,12,14); return button; };
    UIButton *primary = makeButton(self.primaryText ?: @"立即前往",YES); [primary addTarget:self action:@selector(openPrimary) forControlEvents:UIControlEventTouchUpInside];
    UIButton *close = makeButton(self.secondaryText ?: @"以后再说",NO); [close setTitleColor:[UIColor colorWithRed:0.12 green:0.17 blue:0.28 alpha:1] forState:UIControlStateNormal]; close.backgroundColor = [UIColor colorWithRed:0.91 green:0.92 blue:0.96 alpha:1]; [close addTarget:self action:@selector(closePopup) forControlEvents:UIControlEventTouchUpInside];
    UIStackView *buttonRow = [[UIStackView alloc] initWithArrangedSubviews:@[primary,close]]; buttonRow.axis = UILayoutConstraintAxisHorizontal; buttonRow.spacing = 12; buttonRow.distribution = UIStackViewDistributionFillEqually; [stack addArrangedSubview:buttonRow];
}
- (void)openPrimary { NSString *urlString = self.primaryURL; [self dismissViewControllerAnimated:YES completion:^{ NSUserDefaults *defaults = NSUserDefaults.standardUserDefaults; if ([self.displayMode isEqualToString:@"once"]) [defaults setBool:YES forKey:XYShownOnceKey]; else if (![self.displayMode isEqualToString:@"every"]) [defaults setObject:NSDate.date forKey:XYLastShownKey]; if (!urlString.length) return; NSURL *url = [NSURL URLWithString:urlString]; NSString *scheme = url.scheme.lowercaseString; if (url && ([scheme isEqualToString:@"https"] || [scheme isEqualToString:@"http"])) { [UIApplication.sharedApplication openURL:url options:@{} completionHandler:nil]; } }]; }
- (void)closePopup { [self dismissViewControllerAnimated:YES completion:^{ NSUserDefaults *defaults = NSUserDefaults.standardUserDefaults; if ([self.displayMode isEqualToString:@"once"]) [defaults setBool:YES forKey:XYShownOnceKey]; else if (![self.displayMode isEqualToString:@"every"]) [defaults setObject:NSDate.date forKey:XYLastShownKey]; }]; }
@end
static void XYShowConfig(NSDictionary *config) {
    if (![config isKindOfClass:NSDictionary.class] || ![config[@"enabled"] boolValue]) return;
    NSUserDefaults *defaults = NSUserDefaults.standardUserDefaults;
    NSString *mode = XYString(config[@"displayMode"],@"interval");
    if ([mode isEqualToString:@"once"]) { if ([defaults boolForKey:XYShownOnceKey]) return; }
    else if (![mode isEqualToString:@"every"]) { NSDate *last = [defaults objectForKey:XYLastShownKey]; NSInteger days = MAX(1,[config[@"intervalDays"] respondsToSelector:@selector(integerValue)] ? [config[@"intervalDays"] integerValue] : 1); if ([last isKindOfClass:NSDate.class] && [[NSDate date] timeIntervalSinceDate:last] < days * 86400.0) return; }
    UIViewController *top = XYTopController(); if (!top || top.isBeingPresented || top.isBeingDismissed || top.presentedViewController || XYPopupPresented) return;
    XYPopupController *popup = [XYPopupController new]; popup.brandTitle = XYString(config[@"brandTitle"],@"訫云资源"); popup.brandSubtitle = XYString(config[@"brandSubtitle"],@"系统公告"); popup.displayMode = mode; popup.intervalDays = MAX(1,[config[@"intervalDays"] integerValue]); popup.headingText = XYString(config[@"heading"],XYString(config[@"title"],@"訫云科技公告")); popup.bodyText = XYString(config[@"body"],@""); popup.primaryText = XYString(config[@"primaryText"],@"立即查看"); popup.secondaryText = XYString(config[@"secondaryText"],@"稍后再说"); popup.primaryURL = XYString(config[@"primaryUrl"],@""); popup.imageURL = XYString(config[@"imageUrl"],@""); popup.popupTag = XYString(config[@"tag"],@"最新消息"); popup.highlights = [config[@"highlights"] isKindOfClass:NSArray.class] ? config[@"highlights"] : @[];
    popup.modalPresentationStyle = UIModalPresentationOverFullScreen;
    XYPopupPresented = YES; [top presentViewController:popup animated:NO completion:^{ XYPopupPresented = NO; }];
}
static void XYFetchConfig(void) {
    NSString *bundleID = NSBundle.mainBundle.bundleIdentifier;
    if (!bundleID.length || [bundleID hasPrefix:@"com.apple."]) return;
    if (XYRequestInFlight || UIApplication.sharedApplication.applicationState != UIApplicationStateActive) return; XYRequestInFlight = YES;
    NSURL *url = [NSURL URLWithString:XYConfigURL]; if (!url) { XYRequestInFlight = NO; return; }
    NSMutableURLRequest *request = [NSMutableURLRequest requestWithURL:url cachePolicy:NSURLRequestReloadIgnoringLocalCacheData timeoutInterval:8.0]; [request setValue:@"no-cache" forHTTPHeaderField:@"Cache-Control"];
    [[[NSURLSession sharedSession] dataTaskWithRequest:request completionHandler:^(NSData *data, NSURLResponse *response, NSError *error) { XYRequestInFlight = NO; if (error || !data.length || ![response isKindOfClass:NSHTTPURLResponse.class]) return; NSInteger status = ((NSHTTPURLResponse *)response).statusCode; if (status < 200 || status >= 300) return; id json = [NSJSONSerialization JSONObjectWithData:data options:0 error:nil]; if (![json isKindOfClass:NSDictionary.class]) return; dispatch_async(dispatch_get_main_queue(), ^{ XYShowConfig((NSDictionary *)json); }); }] resume];
}
%ctor {
    @autoreleasepool {
        dispatch_async(dispatch_get_main_queue(), ^{
            [[NSNotificationCenter defaultCenter] addObserverForName:UIApplicationDidBecomeActiveNotification object:nil queue:NSOperationQueue.mainQueue usingBlock:^(__unused NSNotification *note) { dispatch_after(dispatch_time(DISPATCH_TIME_NOW,(int64_t)(1.2*NSEC_PER_SEC)),dispatch_get_main_queue(),^{ XYFetchConfig(); }); }];
            if (UIApplication.sharedApplication.applicationState == UIApplicationStateActive) dispatch_after(dispatch_time(DISPATCH_TIME_NOW,(int64_t)(2.0*NSEC_PER_SEC)),dispatch_get_main_queue(),^{ XYFetchConfig(); });
        });
    }
}